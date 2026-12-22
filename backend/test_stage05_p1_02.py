from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import json
import student_lab
import pytest
from fastapi.testclient import TestClient
from main import app

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('COMMDOC_DATA_DIR', str(tmp_path))
    with TestClient(app) as test_client:
        yield test_client


def test_p102_practice_versions_and_execution_binding(client):
    from test_student_lab import register, force_fault, mark_all_fault_regions
    register(client, 'p102versions')
    lab = client.post('/api/stage05/labs/start', json={'mode':'practice'}).json()
    force_fault(client, lab)
    lid = lab['lab_id']
    assert client.post(f'/api/stage05/labs/{lid}/measure', json={'tools':['i_mean','phase_spectrum']}).status_code == 200
    assert client.post(f'/api/stage05/labs/{lid}/observe', json={'marks':mark_all_fault_regions(),'note':'first observation with measured evidence across all regions'}).status_code == 200
    plan = {'diagnosed_faults':['dc_offset','frequency_offset'],'dc_estimator':'mean','frequency_estimator':'fft','actions':['remove_dc','derotate'],'evidence_refs':['i_mean','phase_spectrum'],'risk_acknowledgements':['finite_sample'],'rationale':'first plan uses measured mean and spectrum evidence before compensation'}
    assert client.post(f'/api/stage05/labs/{lid}/plan', json=plan).status_code == 200
    before = client.get(f'/api/stage05/labs/{lid}').json()
    assert before['observation_version'] == 1 and before['plan_version'] == 1
    assert client.post(f'/api/stage05/labs/{lid}/measure', json={'tools':['i_mean','phase_spectrum']}).status_code == 200
    assert client.get(f'/api/stage05/labs/{lid}').json()['observation_versions'] == [{'version':1}]
    assert client.post(f'/api/stage05/labs/{lid}/observe', json={'marks':mark_all_fault_regions(),'note':'second observation after successful supplemental measurement'}).status_code == 200
    assert client.post(f'/api/stage05/labs/{lid}/plan', json=plan).status_code == 200
    run = client.post(f'/api/stage05/labs/{lid}/execute', headers={"X-Practice-Version":"2"}, json={'actions':['remove_dc','derotate'],'dc_gain':1,'frequency_gain':1})
    assert run.status_code == 200, run.text
    view = run.json()
    assert view['execution_binding'] == {'observation_version':2,'plan_version':2}
    assert client.post(f'/api/stage05/labs/{lid}/observe', json={'marks':[],'note':'post execution edit must be rejected'}).status_code == 409
    assert client.post(f'/api/stage05/labs/{lid}/plan', json=plan).status_code == 409
    assert client.post(f'/api/stage05/labs/{lid}/measure', json={'tools':['i_mean']}).status_code == 409

def test_p102_assignment_gate_is_unchanged(client):
    from test_student_lab import register, prepare_submission
    register(client, 'p102assignment')
    lab, _ = prepare_submission(client, 'assignment')
    response = client.post(f'/api/stage05/labs/{lab["lab_id"]}/submit')
    assert response.status_code == 409
    assert response.json()['detail']['code'] == 'POLICY_APPROVAL_PENDING'
    with student_lab._database() as connection:
        assert connection.execute('select count(*) from submissions where lab_id=?',(lab['lab_id'],)).fetchone()[0] == 0

def test_p102_score_reads_bound_plan_and_observation():
    private = student_lab._simulate(321, 'both', 0.35, 0.02)
    observation = {'marks': [{'region_id':i,'fault_type':f} for i in range(8) for f in ('dc_offset','frequency_offset')], 'note':'bound'}
    plan = {'diagnosed_faults':['dc_offset','frequency_offset'],'dc_estimator':'mean','frequency_estimator':'fft','actions':['remove_dc','derotate'],'evidence_refs':['i_mean'],'risk_acknowledgements':['finite_sample'],'rationale':'x'*120}
    execution = {'actions':['remove_dc','derotate'],'before':private['before'],'after':private['before'],'residual_dc_i':0,'residual_frequency_fft':0,'constellation_evm_rms':0}
    state={'observation':{'marks':[],'note':'tampered'},'plan':{'diagnosed_faults':[],'actions':[]},'execution':execution,'validation':{'results':[]},'analysis':{},'execution_binding':{'observation':observation,'plan':plan}}
    score=student_lab._calculate_practice_scores(private,state)
    assert score['dimensions']['problem_diagnosis'] == 30.0
    assert score['dimensions']['solution_decision'] > 0





def test_t1_three_fixed_seeds_same_bound_final_score():
    plan = {'diagnosed_faults':['dc_offset','frequency_offset'],'actions':['remove_dc','derotate'],'dc_estimator':'mean','frequency_estimator':'fft','evidence_refs':['i_mean'],'risk_acknowledgements':['finite_sample'],'rationale':'x'*120}
    obs = {'marks':[{'region_id':i,'fault_type':f} for i in range(8) for f in ('dc_offset','frequency_offset')],'note':'x'}
    for seed in (123, 321, 987):
        private = student_lab._simulate(seed, 'both', .35, .02)
        ex = {'actions':['remove_dc','derotate'],'before':private['before'],'after':private['before'],'residual_dc_i':0,'residual_frequency_fft':0,'constellation_evm_rms':0}
        final = {'observation':obs,'plan':plan,'execution':ex,'validation':{'results':[]},'analysis':{},'execution_binding':{'observation':obs,'plan':plan}}
        direct = dict(final); direct.pop('execution_binding')
        assert student_lab._calculate_practice_scores(private, final) == student_lab._calculate_practice_scores(private, direct)

def test_t2_wrong_diagnosis_and_order_score_lower():
    private = student_lab._simulate(456, 'both', .35, .02)
    good = {'observation':{'marks':[{'region_id':i,'fault_type':f} for i in range(8) for f in ('dc_offset','frequency_offset')]},'plan':{'diagnosed_faults':['dc_offset','frequency_offset'],'actions':['remove_dc','derotate'],'dc_estimator':'mean','frequency_estimator':'fft','evidence_refs':['i_mean'],'risk_acknowledgements':['finite_sample'],'rationale':'x'*120},'execution':{'actions':['remove_dc','derotate'],'before':private['before'],'after':private['before'],'residual_dc_i':0,'residual_frequency_fft':0,'constellation_evm_rms':0},'validation':{'results':[]},'analysis':{}}
    bad = {**good,'execution':{**good['execution'],'actions':['derotate','remove_dc']},'plan':{**good['plan'],'diagnosed_faults':['dc_offset']}}
    assert student_lab._calculate_practice_scores(private,good)['dimensions']['total'] > student_lab._calculate_practice_scores(private,bad)['dimensions']['total']

def test_t4_failed_execution_rolls_back_state(client):
    from test_student_lab import register, force_fault, mark_all_fault_regions
    register(client,'p102t4')
    lab=client.post('/api/stage05/labs/start',json={'mode':'practice'}).json();force_fault(client,lab);lid=lab['lab_id']
    client.post(f'/api/stage05/labs/{lid}/measure',json={'tools':['i_mean','phase_spectrum']})
    client.post(f'/api/stage05/labs/{lid}/observe',json={'marks':mark_all_fault_regions(),'note':'measured evidence across all regions for rollback'})
    plan={'diagnosed_faults':['dc_offset','frequency_offset'],'dc_estimator':'mean','frequency_estimator':'fft','actions':['remove_dc','derotate'],'evidence_refs':['i_mean','phase_spectrum'],'risk_acknowledgements':['finite_sample'],'rationale':'x'*40}
    client.post(f'/api/stage05/labs/{lid}/plan',json=plan)
    with student_lab._database() as c: before=json.loads(c.execute('select state_json from lab_runs where lab_id=?',(lid,)).fetchone()[0])
    bad=client.post(f'/api/stage05/labs/{lid}/execute',json={'actions':['remove_dc','derotate'],'dc_gain':1,'frequency_gain':1.5})
    assert bad.status_code in (200,422)
    if bad.status_code==422:
        with student_lab._database() as c: after=json.loads(c.execute('select state_json from lab_runs where lab_id=?',(lid,)).fetchone()[0])
        assert after['execution'] == before['execution']

"""Synthetic Practice acceptance. All grades checked against a closed-form oracle."""
import json, os, threading, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).parent))
from test_student_lab import  register, mark_all_fault_regions, prepare_submission
import student_lab as lab

OBS = dict(marks=mark_all_fault_regions(), note="Measured both anomalies across eight windows.")
MEAS = dict(tools=["i_mean","phase_spectrum"])
CHECKS = dict(checks=["paired_ber","residual_dc","residual_frequency","constellation_evm","replay_consistency"])
def plan(two):
    return dict(diagnosed_faults=["dc_offset","frequency_offset"][:1+two],
                actions=["remove_dc","derotate"][:1+two], dc_estimator="mean", frequency_estimator="fft",
                evidence_refs=["initial_ber","i_mean","phase_spectrum"], risk_acknowledgements=["finite_sample","estimator_bias"],
                rationale="Compare the frame mean and the squared spectrum before selecting corrections. "*2)

def action(two):
    return dict(actions=plan(two)["actions"], dc_gain=1, frequency_gain=1)

def log(**data):
    if os.getenv("P102_LOG"):
        with open(os.environ["P102_LOG"],"a",encoding="utf8") as f:
            print(json.dumps(data,ensure_ascii=False), file=f)

def dbstate(url):
    with lab._database() as db:
        key=(url.split("/")[-1],)
        return (json.loads(db.execute("select state_json from lab_runs where lab_id=?",key).fetchone()[0]),
                db.execute("select count(*) from lab_events where lab_id=?",key).fetchone()[0],
                db.execute("select count(*) from submissions where lab_id=?",key).fetchone()[0])

def send(c,u,path,data,expected=200,v=None):
    r=c.post(u+"/"+path,json=data,headers={} if v is None else {"X-Practice-Version":str(v)})
    body=r.json()
    log(url=u,path=path,input=data,version=v,expected=expected,status=r.status_code,
        output={k:b for k,b in body.items() if k not in ("signal","regions")})
    assert r.status_code==expected, (path,r.status_code,body.get("detail"))
    return body

def start(c,seed=123):
    u="/api/stage05/labs/"+c.post("/api/stage05/labs/start",json={"mode":"practice"}).json()["lab_id"]
    private=lab._simulate(seed,"both",.35,.02)
    with lab._database(write=True) as db:
        db.execute("update lab_runs set private_json=?,scenario='both',seed=? where lab_id=?",
                   (json.dumps(private),str(seed),u.split("/")[-1]))
    log(url=u,seed=seed,scenario="both",dc=.35,epsilon=.02)
    send(c,u,"measure",MEAS)
    send(c,u,"observe",OBS)
    return u,private

def finish(c,u,two,v,executed=False):
    if not executed:
        send(c,u,"execute",action(two),v=v)
    e=send(c,u,"validate",CHECKS)["execution"]
    b,a=e["before"]["ber"],e["after"]["ber"]
    analysis=dict.fromkeys("finding_summary quality_analysis resolution_analysis tradeoff_analysis residual_analysis conclusion".split(),
                           "Paired samples allow comparing BER, residual DC and frequency under finite noise.")
    analysis.update(quality_change="improved" if a<b else "worsened" if a>b else "unchanged",
                    metric_refs=["before_ber","after_ber","residual_dc"],limitation_tags=["finite_sample","awgn"])
    send(c,u,"analysis",analysis)
    return send(c,u,"submit",{})

def oracle(p,e,two):
    b,a=e["before"]["ber"],e["after"]["ber"]
    recovery=max(0,min(1,(b-a)/max(b-p["clean_reference_metrics"]["ber"],1/4096)))
    d,f,m=abs(e["residual_dc_i"]),abs(e["residual_frequency_fft"]),e["constellation_evm_rms"]
    passed=sum([a<=b,d<=.12,f<=.004,m<=.45,True])
    result=12*recovery+4*max(0,1-d/.35)+4*max(0,1-f/.02)+3*max(0,1-m/.55)+1+passed/5
    scores=dict(problem_diagnosis=30 if two else 26.5,solution_decision=25 if two else 20,
                operation_order=10 if two else 0,result_quality=round(result,2),analysis_conclusion=1+2+1+1)  # one distinct paragraph repeated six times
    return dict(scores,total=round(sum(scores.values()),2))

@pytest.mark.parametrize("seed",[123,321,987])
@pytest.mark.parametrize("two",[True,False])
def test_T1_pairs(client,seed,two):
    register(client,"pair001")
    rows=[]
    for v in (1,2):
        u,p=start(client,seed)
        if v==2:
            send(client,u,"plan",plan(not two))
            send(client,u,"measure",MEAS)
            send(client,u,"observe",OBS)
        send(client,u,"plan",plan(two))
        receipt=finish(client,u,two,v)
        s,_,count=dbstate(u)
        snap=client.get("/api/student/grades/"+receipt["submission_id"]).json()["snapshot"]
        expected=oracle(p,s["execution"],two)
        log(seed=seed,two=two,v=v,state=s,expected=expected,actual=receipt["dimension_scores"],binding=snap.get("plan_version"))
        assert count==1 and s["execution_binding"]["plan_version"]==v
        assert s["execution_binding"]["plan"]==snap["decision_plan"]==plan(two)
        assert snap["observation"]==OBS and snap["execution"]==s["execution"]
        assert expected==receipt["dimension_scores"]==snap["score"]["dimensions"]
        rows.append(([snap[k] for k in ("initial_data","measurements","observation","decision_plan","execution","validation","analysis")],expected,snap.get("plan_version")))
    assert rows[0][:2]==rows[1][:2]
    assert [r[2] for r in rows]==[1,2]

@pytest.mark.parametrize("first",["plan","execute"])
def test_T4_concurrent(client,monkeypatch,first):
    register(client,"race001")
    u,_=start(client)
    send(client,u,"plan",plan(False))
    locked,overlap=threading.Event(),threading.Event()
    save,auth=lab._save_state,lab._require_student
    def pause(*args):
        if not locked.is_set():
            locked.set()
            assert overlap.wait(8)
        return save(*args)
    def enter(request):
        if locked.is_set():
            overlap.set()
        return auth(request)
    monkeypatch.setattr(lab,"_save_state",pause)
    monkeypatch.setattr(lab,"_require_student",enter)
    ops={"plan":plan(True),"execute":action(False)}
    other=next(k for k in ops if k!=first)
    with ThreadPoolExecutor(2) as pool:
        a=pool.submit(send,client,u,first,ops[first],200,1)
        assert locked.wait(8)
        b=pool.submit(send,client,u,other,ops[other],409,1)
        a.result()
        error=b.result()
    s,n,count=dbstate(u)
    log(first=first,state=s,events=n,rows=count)
    assert "刷新" in error["detail"] and n==5 and count==0
    if first=="plan":
        assert s["execution"] is None and s["plan_version"]==2
        send(client,u,"execute",action(True),v=2)
    else:
        assert s["plan_version"]==1
    s,n,_=dbstate(u)
    assert len(s["plan_versions"])==s["execution_binding"]["plan_version"]==1+(first=="plan")
    assert s["execution"]["actions"]==s["execution_binding"]["plan"]["actions"]==plan(first=="plan")["actions"]
    for key,val in [("plan",plan(True)),("observe",OBS),("measure",MEAS),("execute",action(True))]:
        send(client,u,key,val,409)
    assert dbstate(u)==(s,n,0)

def test_T4_retry(client):
    register(client,"retry001")
    u,_=start(client)
    send(client,u,"plan",plan(True))
    before=dbstate(u)
    send(client,u,"execute",dict(action(True),actions=["remove_dc"]*2),422,1)
    assert dbstate(u)==before and before[0]["execution_binding"] is None
    finish(client,u,True,1)
    assert dbstate(u)[2]==1

@pytest.mark.parametrize("kind",["submitted","unique","ambiguous"])
def test_T6_legacy(client,kind):
    register(client,"legacy102")
    l,_=prepare_submission(client,"practice")
    lid=l["lab_id"]
    u="/api/stage05/labs/"+lid
    s=dbstate(u)[0]
    old={k:s[k] for k in "stage completed_stages measurements observation plan execution validation analysis".split()}
    with lab._database(write=True) as db:
        db.execute("update lab_runs set state_json=? where lab_id=?",(json.dumps(old),lid))
        if kind=="ambiguous":
            db.execute("delete from lab_events where lab_id=? and action='decision_plan_saved'",(lid,))
        if kind=="submitted":
            db.execute("insert into submissions values(?,?,?,?,?,?,?,?,?,?,?)",("legacy102","legacy102",lid,"stage05","practice",1,81.25,'{"dimensions":{"total":81.25}}',"improved",'{"mode":"practice","operation_log":[]}',"2026-11-01"))
    before=dbstate(u)
    assert client.get(u).status_code==200
    log(kind=kind,old=old)
    if kind=="submitted":
        row=client.get("/api/student/grades/legacy102").json()
        log(history=row)
        assert row["total_score"]==81.25 and row.get("version_label")=="历史记录未标注版本"
        assert before==dbstate(u)
    elif kind=="unique":
        receipt=send(client,u,"submit",{})
        assert receipt.get("plan_version")==1 and dbstate(u)[0]["execution_binding"]["plan"]==old["plan"]
    else:
        assert "重新练习" in send(client,u,"submit",{},409)["detail"]
        assert before==dbstate(u) and client.get(u).json()["plan"]==old["plan"]

def test_T2_T5(client):
    register(client,"revision001")
    u,p=start(client)
    for two in (False,True,False):
        send(client,u,"plan",plan(two))
    before=dbstate(u)
    for extra in [dict(score=100),dict(plan_version=1),dict(evidence_refs=["iq_balance"]),dict(evidence_refs=["other:i_mean"])]:
        send(client,u,"plan",{**plan(True),**extra},422)
    assert before==dbstate(u)
    r=finish(client,u,False,3)
    s=dbstate(u)[0]
    assert [v["plan"] for v in s["plan_versions"]]==[plan(False),plan(True),plan(False)]
    assert s["execution_binding"]["plan_version"]==3
    assert r["dimension_scores"]==oracle(p,s["execution"],False)
    send(client,u,"submit",{"score":100,"plan_version":1},409)
    assert dbstate(u)[2]==1
    assert client.get("/api/student/grades/"+r["submission_id"]).json()["total_score"]==r["total_score"]

def test_T3(client):
    register(client,"measure001")
    u,_=start(client)
    send(client,u,"plan",plan(False))
    before=dbstate(u)
    send(client,u,"measure",{"tools":["i_mean"]*2},422)
    assert before==dbstate(u)
    send(client,u,"measure",MEAS)
    errors=[send(client,u,k,p,409)["detail"] for k,p in [("execute",action(False)),("plan",plan(True))]]
    send(client,u,"observe",OBS)
    send(client,u,"plan",plan(True))
    finish(client,u,True,2)
    assert dbstate(u)[0]["plan_versions"][0]==before[0]["plan_versions"][0]
    assert errors==["请先更新观察，再保存方案"]*2

def test_T8(client):
    register(client,"gate001")
    l,_=prepare_submission(client,"assignment")
    u="/api/stage05/labs/"+l["lab_id"]
    assert send(client,u,"submit",{},409)["detail"]["code"]=="POLICY_APPROVAL_PENDING"
    assert dbstate(u)[2]==0
