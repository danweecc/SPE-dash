"""Retest 2011 alarm transitions and hotter profiles on selected versions."""
from guard_trials import *
if __name__=='__main__':
    jobs=[(n,group(p,0),group(p,1),c) for i,n,p in images(sys.argv[1])
          for c in (['drive','both','swrpin','hot','loweff','reflected','overdrive','forward','link','nominal','peer0','peer8','AL'] if i==24 else
          ['hotter'] if i in [3,12,13,14,20,21] else [])]
    jobs.sort(key=lambda j:j[-1]=='hotter')
    with ProcessPoolExecutor(3) as pool,open('guard-recheck.jsonl','w') as f:
        for x in pool.map(safe,jobs):
            f.write(json.dumps(x)+'\n')
            f.flush()
            print(x['file'],x['test'],x.get('error','ok')[:85],flush=True)
