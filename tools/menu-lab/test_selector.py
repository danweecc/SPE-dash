import panel as p
r=p.tk.Tk()
r.withdraw()
a=p.Panel(r)
count=0
for i in range(2):
    a.pick.current(i)
    a.reset()
    assert a.manual
    a.press('c')
    assert a.raw[6]==3 and len(a.raw)==35
    a.press('c')
    a.press('c')
    a.press('s')
    assert a.raw[6]==7-i
    a.temporary()
    for name,group in a.pages.items():
        a.page.set(name)
        a.show_page()
        for frame in group['frames']:
            a.press('>')
            count+=1
print(count,'manual frames')
for i in range(len(p.builds)):
    if not p.available(i):continue
    a.pick.current(i+2)
    a.reset()
    assert a.nv.i==i
    a.mark()
    a.press('x')
    assert a.nv.report()['byte_requests']
r.destroy()
print('selector OK')
