"""A finite multi-armed bandit. No external model, credentials, or source uploads."""
import math,statistics as st


def choose(actions,measure,budget=64):
    """Learn per-patch reward from paired timings, with a no-change exit.

    measure(action, index_within_action) returns candidate / reference time.
    Using the pull index lets different arms see the same development prefix.
    Held-out timings are never used for selection.
    """
    actions=sorted(set(actions))
    if not actions:return None,[]
    if budget<4*len(actions):raise ValueError('Allow four warm starts per action')
    samples={k:[] for k in actions};trace=[]
    for step in range(budget):
        score={k:(st.fmean(1/(1+x) for x in vals)+.24*math.sqrt(2*math.log(step+1)/len(vals)))
               if len(vals)>=4 else 10-len(vals) for k,vals in samples.items()}
        arm=max(actions,key=score.get);index=len(samples[arm]);ratio=measure(arm,index)
        if not math.isfinite(ratio) or ratio<=0:raise ValueError('Invalid latency')
        samples[arm].append(ratio)
        trace.append(dict(step=step+1,action=arm,pull=index+1,index_score=score[arm],ratio=ratio,
                          reward=1/(1+ratio),estimated_reward=st.fmean(1/(1+x) for x in samples[arm])))
    best=max(actions,key=lambda k:st.fmean(1/(1+x) for x in samples[k]))
    return (best if st.median(samples[best])<1 else None),trace


def decide(cases):
    if not cases:return ['no_data']
    if any(not math.isfinite(x) or x<=0 for row in cases for x in row):return ['invalid']
    times,peaks=zip(*cases);failed=[]
    if st.median(times)>.90:failed.append('speed')
    if sum(t>1.05 for t in times)>.2*len(times):failed.append('regressions')
    if st.median(peaks)>1.25:failed.append('memory')
    return failed
