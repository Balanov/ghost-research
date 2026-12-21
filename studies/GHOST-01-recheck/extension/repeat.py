from pathlib import Path
import sys, subprocess
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import trial
if __name__=='__main__':
    if len(sys.argv)!=4:raise SystemExit('repeat.py <cache> <new-directory> <order seed>')
    # lookup_inputs uses SEED+1. Resolve inputs under the primary fixture seed.
    original=trial.SEED
    fixtures=list(trial.lookup_inputs())
    trial.lookup_inputs=lambda: iter(fixtures)
    trial.SEED=int(sys.argv[3])
    out=Path(sys.argv[2]);trial.main(out,Path(sys.argv[1]))
    subprocess.run([sys.executable,'-I','-B',str(root/'summarize.py'),str(out)],check=True,stdout=subprocess.DEVNULL)
    print('fixture seed:',original+1,'order seed:',trial.SEED)
