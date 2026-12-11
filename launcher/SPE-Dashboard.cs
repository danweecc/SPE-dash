// SPE-Dashboard.exe: opens the SPE dashboard in its own Chrome app window and stays running
// for as long as that window is open, for launcher programs that start a program and close
// it at the end of a session (and that won't run cmd.exe or powershell.exe).
//
//  - Chrome runs inside a Windows job object set to "kill on close": however this program
//    ends, even if it is killed outright, Windows closes Chrome with it.
//  - If the program that started this one (its parent process) closes its windows or exits,
//    the dashboard window is closed normally.
//  - If you close the dashboard window, this program exits.
//
// No parameters needed. Optional: --url=http://host:port  --profile-dir=<folder>
//   --profile-match=<text>  (the last two are for testing with a throwaway Chrome profile)
// Log: %TEMP%\spe-dash-session.log
//
// Same Chrome settings as app.bat: own profile in %LOCALAPPDATA%\SPE-dash-chrome, audio
// without a click, no proxy auto-detection, and the window size/position the page saved
// on the server for this PC (?win=<PC name>).
//
// Build (C# 5, compiler included with Windows' .NET Framework): run launcher\build.cmd
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Management;
using System.Net;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Threading;

static class SpeDashboard {
  static string logFile = Path.Combine(Path.GetTempPath(), "spe-dash-session.log");
  static string profileMatch = "SPE-dash-chrome";

  static void Say(string m) {
    try { File.AppendAllText(logFile, DateTime.Now.ToString("HH:mm:ss.fff") + "  " + m + Environment.NewLine); } catch { }
  }

  static int Main(string[] args) {
    try { return Run(args); }
    catch (Exception e) { Say("ERROR: " + e); return 1; }
  }

  static string Arg(string[] args, string name, string def) {
    foreach (var a in args) if (a.StartsWith("--" + name + "=")) return a.Substring(name.Length + 3);
    return def;
  }

  static int Run(string[] args) {
    string urlFile = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "server-url.txt");   // see app.bat
    string defUrl = File.Exists(urlFile) ? File.ReadAllLines(urlFile)[0].Trim() : "http://localhost:8080";
    string url = Arg(args, "url", defUrl).TrimEnd('/');
    string profileDir = Arg(args, "profile-dir", Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SPE-dash-chrome"));
    profileMatch = Arg(args, "profile-match", "SPE-dash-chrome");
    File.WriteAllText(logFile, DateTime.Now + "  SPE-Dashboard.exe started (" + Process.GetCurrentProcess().MainModule.FileName + ")" + Environment.NewLine);

    string pf = Environment.GetEnvironmentVariable("ProgramFiles");
    string pf86 = Environment.GetEnvironmentVariable("ProgramFiles(x86)");
    string lad = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    string chrome = new[] { pf, pf86, lad }.Where(d => !string.IsNullOrEmpty(d))
      .Select(d => Path.Combine(d, @"Google\Chrome\Application\chrome.exe")).FirstOrDefault(File.Exists);
    if (chrome == null) { Say("chrome.exe not found"); return 1; }

    string pc = Environment.MachineName;
    string size = "520,520", pos = null;   // first-time defaults
    try {
      var req = (HttpWebRequest)WebRequest.Create(url + "/api/window/" + pc);
      req.Timeout = 2000; req.Proxy = null;
      using (var resp = req.GetResponse()) using (var rd = new StreamReader(resp.GetResponseStream())) {
        var m = Regex.Match(rd.ReadToEnd().Trim(), @"^(\d+,\d+);(-?\d+,-?\d+)$");
        if (m.Success) { size = m.Groups[1].Value; pos = m.Groups[2].Value; }
      }
    } catch (Exception e) { Say("no saved window size (" + e.Message + ")"); }

    string chromeArgs = "--user-data-dir=\"" + profileDir + "\" --autoplay-policy=no-user-gesture-required --no-proxy-server" +
      " --no-first-run --no-default-browser-check --window-size=" + size +
      (pos != null ? " --window-position=" + pos : "") + " --app=" + url + "/?win=" + pc;
    Say("chrome:  " + chrome);
    Say("args:    " + chromeArgs);

    // A Chrome already running this profile would take over the new window and keep running
    // outside our control, so close it first.
    CloseProfileChrome();
    Say("earlier dashboard windows closed");

    IntPtr job = Job.JoinKillOnClose();   // Chrome, started below, inherits the job
    GC.KeepAlive(job);
    int parentId = ParentId(Process.GetCurrentProcess().Id);
    Process parent = null;
    try { parent = Process.GetProcessById(parentId); } catch { }
    Say("job ready; parent " + parentId + " (" + (parent != null ? parent.ProcessName : "gone") + ")");

    var first = Process.Start(new ProcessStartInfo(chrome, chromeArgs) { UseShellExecute = false });
    Say("chrome started, pid " + first.Id);

    // Watch the profile's processes, not just the chrome.exe started above: Chrome sometimes
    // hands over to a new process and the first one exits (e.g. when it applies an update).
    // Also watch the parent's windows: some programs (SDR Console) keep their process running
    // for ~30 s after their window closes, so waiting for the process to exit is too slow.
    // Once the parent has had a visible window and then has none for 1 s, end the session.
    int parentWins = parent != null ? Win.VisibleWindows(parentId) : 0;
    bool parentHadWindow = parentWins > 0;
    int noWindowTicks = 0;
    Say("parent has " + parentWins + " visible window(s)");

    bool seen = false, firstGone = false;
    var t0 = DateTime.Now;
    while (true) {
      Thread.Sleep(500);
      if (parent != null && parent.HasExited) { Say("parent exited: closing the dashboard"); CloseProfileChrome(); break; }
      if (parent != null) {
        int w = Win.VisibleWindows(parentId);
        if (w > 0) { parentHadWindow = true; noWindowTicks = 0; }
        else if (parentHadWindow && ++noWindowTicks >= 2) { Say("parent's windows closed: closing the dashboard"); CloseProfileChrome(); break; }
      }
      int n = ProfileChrome(false).Length;
      if (n > 0 && !seen) { seen = true; Say("dashboard running (" + n + " chrome processes)"); }
      if (!firstGone && first.HasExited) { firstGone = true; Say("first chrome.exe exited; " + n + " profile processes remain"); }
      if (seen && n == 0) { Say("dashboard closed"); break; }
      if (!seen && (DateTime.Now - t0).TotalSeconds > 20) { Say("chrome never started with this profile"); return 1; }
    }
    return 0;
  }

  // chrome.exe processes using our profile; mainOnly = the browser process(es), not renderers.
  static int[] ProfileChrome(bool mainOnly) {
    using (var s = new ManagementObjectSearcher("SELECT ProcessId, CommandLine FROM Win32_Process WHERE Name='chrome.exe'")) {
      return s.Get().Cast<ManagementObject>().Where(o => {
        var cl = o["CommandLine"] as string;
        return cl != null && cl.IndexOf(profileMatch, StringComparison.OrdinalIgnoreCase) >= 0 && (!mainOnly || !cl.Contains("--type="));
      }).Select(o => Convert.ToInt32(o["ProcessId"])).ToArray();
    }
  }

  // Polite close (WM_CLOSE, as if the X button was clicked), then force after 5 s.
  static void CloseProfileChrome() {
    foreach (int id in ProfileChrome(true)) {
      try { Process.Start(new ProcessStartInfo("taskkill", "/PID " + id) { CreateNoWindow = true, UseShellExecute = false }).WaitForExit(3000); } catch { }
    }
    for (int i = 0; i < 20 && ProfileChrome(false).Length > 0; i++) Thread.Sleep(250);
    foreach (int id in ProfileChrome(false)) { try { Process.GetProcessById(id).Kill(); } catch { } }
  }

  static int ParentId(int pid) {
    using (var s = new ManagementObjectSearcher("SELECT ParentProcessId FROM Win32_Process WHERE ProcessId=" + pid))
      foreach (ManagementObject o in s.Get()) return Convert.ToInt32(o["ParentProcessId"]);
    return 0;
  }
}

static class Win {
  delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32")] static extern bool EnumWindows(EnumProc p, IntPtr l);
  [DllImport("user32")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32")] static extern IntPtr GetWindow(IntPtr h, uint cmd);
  // Visible top-level, unowned windows of a process (owned popups and tool windows don't count).
  public static int VisibleWindows(int pid) {
    int n = 0;
    EnumWindows((h, l) => {
      uint p; GetWindowThreadProcessId(h, out p);
      if (p == (uint)pid && IsWindowVisible(h) && GetWindow(h, 4 /* GW_OWNER */) == IntPtr.Zero) n++;
      return true;
    }, IntPtr.Zero);
    return n;
  }
}

static class Job {
  [StructLayout(LayoutKind.Sequential)] struct BASIC { public long a, b; public uint LimitFlags; public UIntPtr c, d; public uint e; public UIntPtr f; public uint g, h; }
  [StructLayout(LayoutKind.Sequential)] struct IO { public ulong a, b, c, d, e, f; }
  [StructLayout(LayoutKind.Sequential)] struct EXT { public BASIC Basic; public IO Io; public UIntPtr g, h, i, j; }
  [DllImport("kernel32", SetLastError = true)] static extern IntPtr CreateJobObject(IntPtr a, string n);
  [DllImport("kernel32", SetLastError = true)] static extern bool SetInformationJobObject(IntPtr j, int c, ref EXT i, int l);
  [DllImport("kernel32", SetLastError = true)] static extern bool AssignProcessToJobObject(IntPtr j, IntPtr p);
  [DllImport("kernel32")] static extern IntPtr GetCurrentProcess();
  // Put this process in a kill-on-close job; processes it starts afterwards inherit it.
  public static IntPtr JoinKillOnClose() {
    IntPtr job = CreateJobObject(IntPtr.Zero, null);
    var info = new EXT(); info.Basic.LimitFlags = 0x2000; // JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if (!SetInformationJobObject(job, 9, ref info, Marshal.SizeOf(typeof(EXT)))) throw new Exception("SetInformationJobObject " + Marshal.GetLastWin32Error());
    if (!AssignProcessToJobObject(job, GetCurrentProcess())) throw new Exception("AssignProcessToJobObject " + Marshal.GetLastWin32Error());
    return job;
  }
}
