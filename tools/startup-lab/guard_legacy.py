"""Regression for earlier 1.3K builds with RD9 pulled high at idle."""
from guard_trials import *
if __name__=='__main__':
    jobs=[(n,group(p,0),group(p,1),c) for i,n,p in images(sys.argv[1]) if i in (9,11) for c in cases+['rd9']]
    with ProcessPoolExecutor(4) as pool,open('guard-legacy.jsonl','w') as f:
        for x in pool.map(safe,jobs):
            f.write(json.dumps(x)+'\n')
            f.flush()
            print(x['file'],x['test'],x.get('error','ok')[:80],flush=True)
