"""验证实验 101 至 104 的线上记录、100 对照完整性与每个训练组的奖励。"""
from backend.publish_grpo import prepare
from backend.experiments import load
from backend.grpo_reward import Store,sha,reward,ROOT
from backend.report_metrics import norm
import json,statistics as st,hashlib

from backend.replace_reward import extra
from backend.lex_audit import attach_pairs
import sys

def audit(db,version=101):
    versions,cfg,pairs,groups,lib,items=prepare(db,version)
    meta=cfg['models']['grpo']
    archive=ROOT/meta['path']/'adapter_model.safetensors'
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==meta['adapter_sha']
    assert meta['parent_sha']==cfg['models']['sft']['adapter_sha']
    assert versions[100]['digest']==meta['base_experiment']
    with db.connect() as c,c.cursor() as q:
        published_cfg,published=load(q,versions[version]['digest'])
        q.execute("SELECT stage,batch_id,payload FROM grpo_record WHERE run_id=%s",(meta['run'],))
        records={(name,i):json.loads(payload) for name,i,payload in q.fetchall()}
    for a,b in zip(groups,published,strict=True):
        assert a['rows'][:-1]==b['rows'][:-1]
        row=b['rows'][-1]
        assert a['rows'][-1]=={k:v for k,v in row.items() if k not in ('review','replacements')}
        a['rows'][-1]['review']=row['review']
        assert ('total' in row['review'] and (row['review']['total'] is None)==row['review']['failed'])
    if version in (102,103,104):
        attach_pairs(db,groups,cfg,versions,lib)
        assert cfg['replacement_audit']==published_cfg['replacement_audit'] and groups==published
        print('replacements',cfg['replacement_audit']['results'])
    if version==104:
        from backend.precision import rubric
        assert rubric(groups,lib)==published_cfg['rubric'] and len(published_cfg['rubric'])==180
        assert meta['calibration']==published_cfg['models']['grpo']['calibration']
        assert len(meta['calibration']['cases'])==24
        assert records['calibration',0]=={k:v for k,v in meta['calibration'].items() if k!='cases'}
        with db.connect() as c,c.cursor() as q:
            old=load(q,versions[103]['digest'])[0]['models']['grpo']
            assert old['run']!=meta['run'] and old['reward_sha']!=meta['reward_sha']
            q.execute("SELECT payload FROM grpo_record WHERE run_id=%s AND stage='before' AND batch_id=-1",(old['run'],))
            assert records['before',-1]['rows']==json.loads(q.fetchone()[0])['rows']
        print('PASS semantic calibration and identical initial answers')
    if version in (103,104):
        with db.connect() as c,c.cursor() as q:
            q.execute("SELECT payload FROM experiment_item WHERE run_sha=%s AND kind='sample' ORDER BY seq",(versions[version]['digest'],))
            assert [json.loads(v) for v, in q.fetchall()]==pairs
        assert published_cfg['models']['grpo']['focus']['corpus_sha']==sha(pairs[20:])
        assert meta['data_sha']==sha(pairs)!=cfg['models']['sft']['data_sha']
    active=awarded=distinct=retopped=0
    for stage,n in [('before',-1),('after',-1)]+[('train',i) for i in range(13)]:
        b=records[stage,n]
        for entry,(value,judge) in zip(b['rows'],b['scores'],strict=True):
            x,y=pairs[entry['i']],entry['text'] if entry['complete'] else ''
            assert entry['ids']
            base=reward(x,y,judge,lib)
            if version in (102,103,104):
                swaps,bonus=extra(x,y,judge,judge['alignment'],lib)
                assert judge['swaps']==swaps and judge['bonus']==bonus and judge['base']==base
                assert round(base+bonus,6)==value
            else:assert base==value
        if version in (102,103,104):
            bonuses=[j['bonus'] for _,j in b['scores']]
            if stage=='train':
                awarded+=sum(v>0 for v in bonuses)
                distinct+=sum(len(set(bonuses[i:i+4]))>1 for i in range(0,len(bonuses),4))
                # 额外奖励是否改变本组最高分候选集合（含并列）
                def winners(values):
                    return {i for i,v in enumerate(values) if v==max(values)}
                for j in range(0,len(bonuses),4):
                    sample=b['scores'][j:j+4]
                    retopped+=winners([v for v,_ in sample])!=winners([d['base'] for _,d in sample])
            else:print(stage,'unaugmented reward',st.mean(j['base'] for _,j in b['scores']))
        r=[v for v,_ in b['scores']]
        if stage=='train':
            cnt=sum(len(set(r[j:j+4]))>1 for j in range(0,len(r),4))
            active+=cnt
            assert meta['history'][n]['active']==cnt
            assert abs(meta['history'][n]['reward']-st.mean(r))<1e-6
        else:
            scores=meta['initial' if stage=='before' else 'final']
            assert scores['failed']==sum(v<0 for v in r) and abs(scores['mean']-st.mean(r))<1e-6
    if version in (102,103,104):print('awarded',awarded,'differentiated groups',distinct,'changed top set',retopped)
    print('PASS rewards 400 training + 40 validation, active',active,meta['initial'],meta['final'])
    for selection in (published,published[16:30]):
        for k in (3,4,5):
            rs=[g['rows'][k] for g in selection]
            fail=[g['id'] for g in selection if g['rows'][k]['review']['failed']]
            text=lambda r:''.join(t for t,_ in r['parts'])
            print(len(rs),rs[0]['code'],'failed',fail,'cover',round(st.mean(r['metrics']['coverage'] for r in rs),2),
                  'outside',sum(r['metrics']['total']-r['metrics']['inside'] for r in rs),
                  'length',round(st.mean(len(norm(text(r))) for r in rs),2))
    print('PASS source',versions[100]['digest'],'published',versions[version]['digest'])

if __name__=='__main__':audit(Store(),104 if '--semantic' in sys.argv else 103 if '--focus' in sys.argv else 102 if '--align' in sys.argv else 101)
