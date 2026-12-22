import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { Dispatch, SetStateAction } from 'react'
import { apiRequest, apiUrl } from './api'
import { ChartFrame } from './DataViz'
import './StudentPortal.css'
import './DataViz.css'

type Student = { student_id: string; display_name: string; created_at: string }
type Mode = 'practice' | 'assignment'
type Fault = 'dc_offset' | 'frequency_offset'
type Action = 'remove_dc' | 'derotate'
type Metric = { n_errors: number; n_bits: number; ber: number }
type Region = { region_id: number; symbol_start: number; symbol_end_exclusive: number; mean_i: number; mean_q: number; rms: number; phase_slope_estimate: number }
type Execution = { actions: Action[]; dc_estimator: string; frequency_estimator: string; dc_hat: number; epsilon_hat: number; dc_gain: number; frequency_gain: number; before: Metric; after: Metric; residual_dc_i: number; residual_frequency_fft: number; residual_frequency_slope: number; constellation_evm_rms: number; steps: { operation: Action; label: string; parameters: Record<string, number>; metrics: Metric }[]; samples: { i: number[]; q: number[] } }
type Check = { check: string; passed: boolean; [key: string]: unknown }
type AnalysisDraft = { finding_summary: string; quality_change: 'unselected' | 'improved' | 'unchanged' | 'worsened'; quality_analysis: string; resolution_analysis: string; tradeoff_analysis: string; residual_analysis: string; conclusion: string; metric_refs: string[]; limitation_tags: string[] }
type Lab = { plan_version?: number | null; plan_versions?: {version:number}[]; lab_id: string; mode: Mode; title: string; background: string; objective: string; requirements: string[]; stage: number; completed_stages: number[]; n_symbols: number; eb_n0_db: number; before: Metric; signal: { i: number[]; q: number[]; constellation: { i: number; q: number }[] }; regions: Region[]; measurements: Record<string, Record<string, number | string>>; observation: { marks: { region_id: number; fault_type: Fault }[]; note: string } | null; plan: { diagnosed_faults: Fault[]; dc_estimator: string; frequency_estimator: string; actions: Action[]; evidence_refs: string[]; risk_acknowledgements: string[]; rationale: string } | null; execution: Execution | null; validation: { checks: string[]; results: Check[]; passed_count: number; total_count: number } | null; analysis: AnalysisDraft | null; submission_count: number; submissions_remaining: number | null; best_assignment_score: number | null; seed: string | null }
type Submission = { submission_id?: string; lab_id?: string; experiment_name?: string; mode?: Mode; attempt_number?: number; attempt_count?: number; status?: string; dimension_scores?: Scores | null; total_score?: number | null; best_score?: number | null; outcome?: string; submitted_at?: string }
type Scores = { problem_diagnosis: number; solution_decision: number; operation_order: number; result_quality: number; analysis_conclusion: number; total: number }
type PracticeReview = { teacher_review_status?: string; review_status?: string; analysis_explanation?: string; actual_fault: { scenario: string; dc_offset: number; epsilon: number }; paired_clean_metrics: Metric; coaching: string }
type PracticeMarkDetail = { region_id: number; fault_type: Fault; reason: string }
type PortalProps = { route: string }

const stages = ['问题诊断', '方案决策', '实际执行', '结果校验', '综合分析']
const stagePath = '/api/stage05/labs'
const actions: { id: Action; title: string; description: string }[] = [
  { id: 'remove_dc', title: '扣除 I 路 DC', description: '用所选统计量估计接收均值，再按增益扣除。' },
  { id: 'derotate', title: '反向旋转载波', description: '按选定频偏估计器和增益校正每个复基带符号。' },
]
const checks = [
  { id: 'paired_ber', title: '配对 BER', description: '同一发送比特帧，比较补偿前后的误码数。' },
  { id: 'residual_dc', title: 'I 路残留偏置', description: '处理后 I 路均值应位于 ±0.12 内。' },
  { id: 'residual_frequency', title: '残余载波频偏', description: 'FFT 残偏应位于 ±0.004 cycles/symbol 内。' },
  { id: 'constellation_evm', title: '星座 EVM', description: '符号误差矢量 RMS 应不超过 0.45。' },
  { id: 'replay_consistency', title: '确定性重放', description: '以相同参数逐样本重现本次处理结果。' },
]
const emptyAnalysis: AnalysisDraft = { finding_summary: '', quality_change: 'unselected', quality_analysis: '', resolution_analysis: '', tradeoff_analysis: '', residual_analysis: '', conclusion: '', metric_refs: [], limitation_tags: [] }
function textError(error: unknown) { return error instanceof Error ? error.message : '请求未完成，请重试。' }
function formatNumber(value: number, digits = 5) { return Number.isFinite(value) ? value.toFixed(digits) : '—' }
function formatBer(value: number) { return value === 0 ? '0.0000' : value.toFixed(4) }
function toggle<T extends string>(values: T[], value: T) { return values.includes(value) ? values.filter(item => item !== value) : [...values, value] }
function Icon({ name }: { name: 'wave' | 'grade' | 'user' | 'bolt' | 'download' }) {
  const paths: Record<typeof name, string> = { wave: 'M3 12h4l3-8 4 16 3-8h4', grade: 'M12 3l2.8 5.7 6.2.9-4.5 4.4 1.1 6.2L12 17.3l-5.6 2.9 1.1-6.2L3 9.6l6.2-.9L12 3z', user: 'M20 21a8 8 0 0 0-16 0M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z', bolt: 'M13 2 4 14h7l-1 8 10-13h-7l1-7z', download: 'M12 3v12m-5-5 5 5 5-5M4 20h16' }
  return <svg className="sp-icon" viewBox="0 0 24 24" aria-hidden="true"><path d={paths[name]} /></svg>
}

export default function StudentPortalApp({ route }: PortalProps) {
  const [student, setStudent] = useState<Student | null>(null)
  const [checkingSession, setCheckingSession] = useState(true)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [authKind, setAuthKind] = useState<'login' | 'register'>('login')
  const [studentId, setStudentId] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [password, setPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [mode, setMode] = useState<Mode>(() => window.localStorage.getItem('commdoctor:stage05:mode') === 'assignment' ? 'assignment' : 'practice')
  const [lab, setLab] = useState<Lab | null>(null)
  const [grades, setGrades] = useState<Submission[]>([])
  const [detail, setDetail] = useState<Record<string, unknown> | null>(null)
  const [submission, setSubmission] = useState<Record<string, unknown> | null>(null)
  const [hint, setHint] = useState<string[]>([])
  const [hintVisible, setHintVisible] = useState(false)
  const [stage, setStage] = useState(1)
  const [tools, setTools] = useState<string[]>([])
  const [faultType, setFaultType] = useState<Fault>('dc_offset')
  const [marks, setMarks] = useState<{ region_id: number; fault_type: Fault }[]>([])
  const [observationNote, setObservationNote] = useState('')
  const [diagnosed, setDiagnosed] = useState<Fault[]>([])
  const [noFaultSelected, setNoFaultSelected] = useState(false)
  const [dcEstimator, setDcEstimator] = useState('')
  const [frequencyEstimator, setFrequencyEstimator] = useState('')
  const [plannedActions, setPlannedActions] = useState<Action[]>([])
  const [evidenceRefs, setEvidenceRefs] = useState<string[]>([])
  const [riskAcknowledgements, setRiskAcknowledgements] = useState<string[]>([])
  const [rationale, setRationale] = useState('')
  const [executionActions, setExecutionActions] = useState<Action[]>([])
  const [dcGain, setDcGain] = useState(1)
  const [frequencyGain, setFrequencyGain] = useState(1)
  const [preview, setPreview] = useState<Execution | null>(null)
  const [selectedChecks, setSelectedChecks] = useState<string[]>([])
  const [analysisDraft, setAnalysisDraft] = useState<AnalysisDraft>(emptyAnalysis)
  const [dataPage, setDataPage] = useState(0)
  const call = useCallback(async <T,>(path: string, init?: RequestInit) => apiRequest<T>(apiUrl(path), { ...init, credentials: 'include' }), [])
  const requestJson = useCallback(<T,>(path: string, body: unknown, method = 'POST') => call<T>(path, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }), [call])
  useEffect(() => {
    let mounted = true
    call<{ student: Student }>('/api/student/me').then(result => { if (mounted) setStudent(result.student) }).catch(() => { if (mounted) setStudent(null) }).finally(() => { if (mounted) setCheckingSession(false) })
    return () => { mounted = false }
  }, [call])

  useEffect(() => {
    if (!student || route !== '/stage05') return
    let mounted = true
    call<Lab>(stagePath + '/current?mode=' + mode).then(next => { if (!mounted) return; setLab(next); setStage(Math.max(1, next.stage)); setMarks(next.observation?.marks ?? []); setObservationNote(next.observation?.note ?? ""); setHint([]); setHintVisible(false); setPreview(null); setSubmission(null); setDataPage(0); setTools([]); setDcGain(next.execution?.dc_gain ?? 1); setFrequencyGain(next.execution?.frequency_gain ?? 1); if (!next.plan) { setDiagnosed([]); setNoFaultSelected(false); setDcEstimator(''); setFrequencyEstimator(''); setPlannedActions([]); setExecutionActions([]); setEvidenceRefs([]); setRiskAcknowledgements([]); setRationale('') } if (!next.validation) setSelectedChecks([]); if (!next.analysis) setAnalysisDraft(emptyAnalysis); if (next.observation) { setMarks(next.observation.marks); setObservationNote(next.observation.note) } if (next.plan) { setDiagnosed(next.plan.diagnosed_faults); setNoFaultSelected(next.plan.diagnosed_faults.length === 0); setDcEstimator(next.plan.dc_estimator); setFrequencyEstimator(next.plan.frequency_estimator); setPlannedActions(next.plan.actions); setExecutionActions(next.execution?.actions ?? next.plan.actions); setEvidenceRefs(next.plan.evidence_refs); setRiskAcknowledgements(next.plan.risk_acknowledgements); setRationale(next.plan.rationale) } if (next.execution) { setExecutionActions(next.execution.actions); setDcGain(next.execution.dc_gain); setFrequencyGain(next.execution.frequency_gain) } if (next.validation) setSelectedChecks(next.validation.checks); if (next.analysis) setAnalysisDraft(next.analysis) }).catch(err => { if (mounted) setError(textError(err)) }).finally(() => { if (mounted) setLoading(false) })
    return () => { mounted = false }
  }, [student, route, mode, call])

  const run = useCallback(async (operation: () => Promise<void>) => {
    setError(''); setSuccess(''); setLoading(true)
    try { await operation() } catch (err) { setError(textError(err)) } finally { setLoading(false) }
  }, [])
  const signIn = () => run(async () => {
    setError(''); const endpoint = authKind === 'register' ? '/api/student/register' : '/api/student/login'
    const body = authKind === 'register' ? { student_id: studentId, display_name: displayName, password } : { student_id: studentId, password }
    const result = await requestJson<{ student: Student }>(endpoint, body); setStudent(result.student); setPassword(''); window.location.hash = route === '/' ? '#/student' : '#' + route; setSuccess(authKind === 'register' ? '学生档案已建立，当前浏览器已登录。' : '登录成功，实验记录已同步。')
  })
  const logout = () => run(async () => { await requestJson('/api/student/logout', {}); setStudent(null); setLab(null); setGrades([]); window.location.hash = '#/student' })
  const startLab = (selected: Mode) => run(async () => {
    window.localStorage.setItem('commdoctor:stage05:mode', selected); setMode(selected)
    const next = await requestJson<Lab>(stagePath + '/start', { mode: selected }); setLab(next); setStage(Math.max(1, next.stage)); setSubmission(null); setSuccess('实验帧已由通信链路模型生成；再次进入将恢复本轮状态。'); window.location.hash = '#/stage05'
  })
  const showGrades = useCallback(async () => { const result = await call<{ records?: Submission[] }>('/api/student/grades'); setGrades(Array.isArray(result.records) ? result.records : []) }, [call])
  useEffect(() => {
    if (!student || route !== '/grades') return
    let mounted = true
    call<{ records?: Submission[] }>('/api/student/grades').then(result => { if (mounted) setGrades(Array.isArray(result.records) ? result.records : []) }).catch(err => { if (mounted) setError(textError(err)) })
    return () => { mounted = false }
  }, [student, route, call])

  const nav = <header className="sp-topbar"><a className="sp-brand" href="#/student"><span className="sp-brand-mark"><Icon name="wave" /></span><span>CommDoctor <small>通信实验平台</small></span></a><nav className="sp-main-nav" aria-label="学生主导航"><a className={route === '/student' ? 'active' : ''} href="#/student">实验大厅</a><a className={route === '/grades' ? 'active' : ''} href="#/grades">我的成绩</a><a className={route === '/account' ? 'active' : ''} href="#/account">修改密码</a></nav><div className="sp-profile">{student ? <><span className="sp-avatar">{student.display_name.slice(0, 1)}</span><span className="sp-user-name">{student.display_name}<small>{student.student_id}</small></span><button className="sp-logout" type="button" onClick={logout}>退出</button></> : <span className="sp-status-dot">学生端</span>}</div></header>

  if (checkingSession) return <main className="sp-page sp-loading"><div className="sp-spinner" aria-label="正在恢复登录状态" />正在安全恢复学生实验状态…</main>
  if (!student) return <main className="sp-auth-wrap"><section className="sp-auth-hero"><div className="sp-auth-mark"><Icon name="wave" /></div><p className="sp-overline">COMMDOC · COMMUNICATION LAB</p><h1>让每一次判断，<br />都落在真实信号上。</h1><p>从 I/Q 监测帧出发，完成诊断、选型、补偿与验证。每一步都基于同一份可复核的 BPSK 信道数据。</p><div className="sp-auth-signal" aria-hidden="true"><svg viewBox="0 0 440 120"><path d="M0 62h38l12-32 22 64 18-45 17 13h42l14-19 14 38 15-22h62l15-34 23 66 17-49 17 19h46l18-31 22 43 17-10h31" /></svg></div><span className="sp-auth-foot">STAGE 05 · 多故障联合诊断</span></section><section className="sp-auth-panel"><div className="sp-auth-switch"><button className={authKind === 'login' ? 'selected' : ''} onClick={() => { setAuthKind('login'); setError('') }}>学生登录</button><button className={authKind === 'register' ? 'selected' : ''} onClick={() => { setAuthKind('register'); setError('') }}>创建档案</button></div><h2>{authKind === 'login' ? '回到实验台' : '建立学生档案'}</h2><p className="sp-auth-copy">{authKind === 'login' ? '登录后继续上次保存的测量与实验进度。' : '仅用于课程实验身份标记；请使用虚构的教学账号。'}</p><form onSubmit={event => { event.preventDefault(); void signIn() }}><label>学生账号<input value={studentId} onChange={event => setStudentId(event.target.value)} autoComplete="username" required minLength={3} maxLength={32} placeholder="例如 student-001" /></label>{authKind === 'register' && <label>显示名称<input value={displayName} onChange={event => setDisplayName(event.target.value)} autoComplete="nickname" required maxLength={48} placeholder="实验台上的称呼" /></label>}<label>密码<input type="password" value={password} onChange={event => setPassword(event.target.value)} autoComplete={authKind === 'register' ? 'new-password' : 'current-password'} required minLength={authKind === 'register' ? 10 : 1} placeholder={authKind === 'register' ? '至少 10 位' : '输入学生账号密码'} /></label>{error && <div className="sp-alert error" role="alert">{error}</div>}{success && <div className="sp-alert success" role="status">{success}</div>}<button className="sp-primary sp-auth-submit" type="submit" disabled={loading}>{loading ? '正在验证…' : authKind === 'login' ? '登录实验平台' : '创建档案并登录'}</button></form><p className="sp-auth-note">实验数据由本地通信仿真引擎生成，不使用真实学生隐私数据。</p></section></main>

  return <div className="sp-root">{nav}<main className="sp-page">
    {error && <div className="sp-toast error" role="alert">{error}<button type="button" aria-label="关闭错误提示" onClick={() => setError('')}>×</button></div>}
    {success && route !== '/stage05' && <div className="sp-toast success" role="status">{success}<button type="button" aria-label="关闭提示" onClick={() => setSuccess('')}>×</button></div>}
    {route === '/student' && <Lobby mode={mode} setMode={setMode} loading={loading} start={startLab} call={call} />}
    {route === '/stage05' && <Workbench lab={lab} loading={loading} setLab={setLab} setSuccess={setSuccess} run={run} call={call} requestJson={requestJson} mode={mode} stage={stage} setStage={setStage} startLab={startLab} tools={tools} setTools={setTools} faultType={faultType} setFaultType={setFaultType} marks={marks} setMarks={setMarks} observationNote={observationNote} setObservationNote={setObservationNote} diagnosed={diagnosed} setDiagnosed={setDiagnosed} noFaultSelected={noFaultSelected} setNoFaultSelected={setNoFaultSelected} dcEstimator={dcEstimator} setDcEstimator={setDcEstimator} frequencyEstimator={frequencyEstimator} setFrequencyEstimator={setFrequencyEstimator} plannedActions={plannedActions} setPlannedActions={setPlannedActions} evidenceRefs={evidenceRefs} setEvidenceRefs={setEvidenceRefs} riskAcknowledgements={riskAcknowledgements} setRiskAcknowledgements={setRiskAcknowledgements} rationale={rationale} setRationale={setRationale} executionActions={executionActions} setExecutionActions={setExecutionActions} dcGain={dcGain} setDcGain={setDcGain} frequencyGain={frequencyGain} setFrequencyGain={setFrequencyGain} preview={preview} setPreview={setPreview} selectedChecks={selectedChecks} setSelectedChecks={setSelectedChecks} analysisDraft={analysisDraft} setAnalysisDraft={setAnalysisDraft} hint={hint} setHint={setHint} hintVisible={hintVisible} setHintVisible={setHintVisible} dataPage={dataPage} setDataPage={setDataPage} submission={submission} setSubmission={setSubmission} />}
    {route === '/grades' && <Grades records={grades} detail={detail} setDetail={setDetail} call={call} loading={loading} onRefresh={() => void showGrades()} />}
    {route === '/account' && <Account student={student} requestJson={requestJson} loading={loading} run={run} newPassword={newPassword} setNewPassword={setNewPassword} password={password} setPassword={setPassword} setSuccess={setSuccess} />}
    <footer className="sp-footer"><span>CommDoctor · 数字通信故障诊断教学平台</span><span>实验数据由服务端仿真计算 · 同帧配对 · 完整过程留痕</span></footer>
  </main></div>
}

function Lobby({ mode, setMode, loading, start, call }: { mode: Mode; setMode: (mode: Mode) => void; loading: boolean; start: (mode: Mode) => void; call: <T>(path: string, init?: RequestInit) => Promise<T> }) {
  const [lab, setLab] = useState<Lab | null>(null)
  const [error, setError] = useState('')
  const busy = !lab
  useEffect(() => { let alive = true; call<Lab>(stagePath + '/current?mode=' + mode).then(data => { if (alive) setLab(data) }).catch(err => { if (alive) setError(textError(err)) }); return () => { alive = false } }, [mode, call])
  const choose = (next: Mode) => { if (next === mode) return; setLab(null); setError(''); setMode(next); window.localStorage.setItem('commdoctor:stage05:mode', next) }
  return <>
    <section className="sp-lobby-banner"><div><p className="sp-overline">实验大厅 <span>/</span> 数字通信诊断</p><h1>把接收链路，交到你手上。</h1><p>观察真实复基带样本，追踪故障证据，自主安排估计与补偿，最后用同一帧数据检验你的决定。</p><div className="sp-banner-meta"><span><Icon name="wave" />BPSK 复基带</span><span>4096 个符号样本</span><span>同帧配对 BER</span><span>五阶段实验</span></div></div><div className="sp-banner-visual" aria-hidden="true"><svg viewBox="0 0 280 180"><path className="sp-wave-i" d="M8 82c15-50 27-50 42 0s27 50 42 0 27-50 42 0 27 50 42 0 27-50 42 0 27 50 42 0"/><path className="sp-wave-q" d="M8 96c15 35 27 35 42 0s27-35 42 0 27 35 42 0 27-35 42 0 27 35 42 0 27-35 42 0"/></svg><span>RECEIVE CHAIN · SIGNAL MONITOR</span></div></section>
    {error && <div className="sp-alert error" role="alert">{error}</div>}
    <section className="sp-lab-offer"><div className="sp-lab-offer-heading"><div><p className="sp-overline">当前可用实验 · STAGE 05</p><h2>复基带链路多故障诊断与联合补偿</h2><p>面对未知 I 路直流偏置与载波频偏，你要找到信号中的异常，选定估计器，配置补偿次序，并解释残留误差。</p></div><span className="sp-live-label"><i /> 可进入</span></div>
      <div className="sp-lab-facts"><div><small>实验数据</small><strong>独立生成 · 按帧固定</strong><span>学生 ID + 实验版本 + 服务器密钥派生种子</span></div><div><small>信号参数</small><strong>Eb/N₀ {lab?.eb_n0_db ?? 8} dB · {lab?.n_symbols ?? 4096} symbols</strong><span>噪声、比特与候选故障在本轮中固定</span></div><div><small>阶段记录</small><strong>5 个决策关口</strong><span>操作与验证由服务端逐步留痕</span></div></div>
      <div className="sp-mode-picker"><article className={mode === 'practice' ? 'chosen' : ''}><div><span className="sp-mode-index">P</span><div><h3>练习模式</h3><p>可反复生成新帧、查看提示与诊断反馈；提交后展示故障机理。</p></div></div><button type="button" className={mode === 'practice' ? 'sp-primary' : 'sp-secondary'} onClick={() => choose('practice')} aria-pressed={mode === 'practice'}>选择练习</button></article><article className={mode === 'assignment' ? 'chosen' : ''}><div><span className="sp-mode-index assignment">A</span><div><h3>作业模式</h3><p>每名学生的故障和数据独立固定。最多提交两次，取最高分；提交前不披露标准故障。</p></div></div><button type="button" className={mode === 'assignment' ? 'sp-primary' : 'sp-secondary'} onClick={() => choose('assignment')} aria-pressed={mode === 'assignment'}>选择作业</button></article></div>
      <div className="sp-lab-cta"><div><span className="sp-status-dot">{busy ? '正在读取进度' : lab ? '已保存 · ' + lab.completed_stages.length + '/5 阶段完成' : '准备进入'}</span><strong>{mode === 'assignment' ? '剩余提交 ' + (lab?.submissions_remaining ?? 2) + ' 次' : '练习允许重新生成实验帧'}</strong></div><button className="sp-primary" disabled={loading || busy} onClick={() => start(mode)}>{loading ? '正在生成实验…' : lab && lab.stage > 1 ? '继续上次实验' : '进入实验工作台'}<span aria-hidden="true">→</span></button></div>
    </section>
    <section className="sp-lobby-bottom"><div><span className="sp-bottom-icon"><Icon name="grade" /></span><div><h3>你的实验档案</h3><p>按提交时间查看历次报告、评分依据、实际 BER 和完整操作记录。</p></div><a href="#/grades">查看成绩记录 <span>→</span></a></div><div><span className="sp-bottom-icon"><Icon name="user" /></span><div><h3>学生账号设置</h3><p>修改当前学生账号密码，更新后保留已保存的实验与提交记录。</p></div><a href="#/account">管理账号 <span>→</span></a></div></section>
  </>
}

type WBProps = {
  lab: Lab | null; loading: boolean; mode: Mode; stage: number; startLab: (mode: Mode) => void; setLab: Dispatch<SetStateAction<Lab | null>>; setStage: Dispatch<SetStateAction<number>>
  run: (operation: () => Promise<void>) => Promise<void>; call: <T>(path: string, init?: RequestInit) => Promise<T>
  requestJson: <T>(path: string, body: unknown, method?: string) => Promise<T>
  setSuccess: Dispatch<SetStateAction<string>>
  tools: string[]; setTools: Dispatch<SetStateAction<string[]>>; faultType: Fault; setFaultType: Dispatch<SetStateAction<Fault>>
  marks: { region_id: number; fault_type: Fault }[]; setMarks: Dispatch<SetStateAction<{ region_id: number; fault_type: Fault }[]>>
  observationNote: string; setObservationNote: Dispatch<SetStateAction<string>>; diagnosed: Fault[]; setDiagnosed: Dispatch<SetStateAction<Fault[]>>; noFaultSelected: boolean; setNoFaultSelected: Dispatch<SetStateAction<boolean>>
  dcEstimator: string; setDcEstimator: Dispatch<SetStateAction<string>>; frequencyEstimator: string; setFrequencyEstimator: Dispatch<SetStateAction<string>>
  plannedActions: Action[]; setPlannedActions: Dispatch<SetStateAction<Action[]>>; evidenceRefs: string[]; setEvidenceRefs: Dispatch<SetStateAction<string[]>>
  riskAcknowledgements: string[]; setRiskAcknowledgements: Dispatch<SetStateAction<string[]>>; rationale: string; setRationale: Dispatch<SetStateAction<string>>
  executionActions: Action[]; setExecutionActions: Dispatch<SetStateAction<Action[]>>; dcGain: number; setDcGain: Dispatch<SetStateAction<number>>
  frequencyGain: number; setFrequencyGain: Dispatch<SetStateAction<number>>; preview: Execution | null; setPreview: Dispatch<SetStateAction<Execution | null>>
  selectedChecks: string[]; setSelectedChecks: Dispatch<SetStateAction<string[]>>; analysisDraft: AnalysisDraft
  setAnalysisDraft: Dispatch<SetStateAction<AnalysisDraft>>; hint: string[]; setHint: Dispatch<SetStateAction<string[]>>
  hintVisible: boolean; setHintVisible: Dispatch<SetStateAction<boolean>>; dataPage: number; setDataPage: Dispatch<SetStateAction<number>>
  submission: Record<string, unknown> | null; setSubmission: Dispatch<SetStateAction<Record<string, unknown> | null>>
}

function Workbench(props: WBProps) {
  const { lab, loading, mode, stage, startLab, setLab, setStage, run, call, requestJson, setSuccess,
    tools, setTools, faultType, setFaultType, marks, setMarks, observationNote, setObservationNote,
    diagnosed, setDiagnosed, noFaultSelected, setNoFaultSelected, dcEstimator, setDcEstimator, frequencyEstimator, setFrequencyEstimator,
    plannedActions, setPlannedActions, evidenceRefs, setEvidenceRefs, riskAcknowledgements, setRiskAcknowledgements,
    rationale, setRationale, executionActions, setExecutionActions, dcGain, setDcGain, frequencyGain, setFrequencyGain,
    preview, setPreview, selectedChecks, setSelectedChecks, analysisDraft, setAnalysisDraft,
    hint, setHint, hintVisible, setHintVisible, dataPage, setDataPage, submission, setSubmission } = props
  const [practiceFeedback, setPracticeFeedback] = useState<{ lab_id: string; correct_marks: number; incorrect_marks: number; missed_marks: number; identified_faults: string[]; false_positive_details: PracticeMarkDetail[]; missed_mark_details: PracticeMarkDetail[] } | null>(null)
  const accessible = [true, !!lab?.observation, !!lab?.plan, !!lab?.execution, !!lab?.validation]
  const fetchHint = () => run(async () => { const result = await call<{ hints: string[] }>(stagePath + '/' + lab!.lab_id + '/hints'); setHint(result.hints); setHintVisible(true) })
  const versionedPost = (path: string, body: unknown) => call<Lab>(path, {
    method: 'POST', body: JSON.stringify(body),
    headers: { 'Content-Type': 'application/json', ...(lab?.mode === 'practice' ? { 'X-Practice-Version': String(lab.plan_version ?? 0) } : {}) },
  })
  const measure = () => run(async () => { const next = await requestJson<Lab>(stagePath + '/' + lab!.lab_id + '/measure', { tools }); setLab(next); setPreview(null); setPracticeFeedback(null); setSuccess('测量已由本帧 I/Q 信号重新计算，原始随机帧未更换。') })
  const saveDiagnosis = () => run(async () => { const next = await requestJson<Lab>(stagePath + '/' + lab!.lab_id + '/observe', { marks, note: observationNote }); setLab(next); setPracticeFeedback((next as Lab & { practice_diagnostic_feedback?: Omit<NonNullable<typeof practiceFeedback>, "lab_id"> }).practice_diagnostic_feedback ? { lab_id: next.lab_id, ...(next as Lab & { practice_diagnostic_feedback: Omit<NonNullable<typeof practiceFeedback>, "lab_id"> }).practice_diagnostic_feedback } : null); setStage(2); setSuccess(mode === 'practice' ? '诊断已记录。练习模式可在本阶段查看误判与漏检。' : '诊断已记录；作业模式的参考故障保持隐藏。') })
  const savePlan = () => run(async () => { const next = await versionedPost(stagePath + '/' + lab!.lab_id + '/plan', { diagnosed_faults: diagnosed, dc_estimator: dcEstimator, frequency_estimator: frequencyEstimator, actions: plannedActions, evidence_refs: evidenceRefs, risk_acknowledgements: riskAcknowledgements, rationale }); setLab(next); setPreview(null); setExecutionActions(plannedActions); setStage(3); setSuccess('决策方案已保存。你可在实际执行阶段调整具体操作和增益。') })
  const previewRun = () => run(async () => { const result = await requestJson<{ preview: Execution }>(stagePath + '/' + lab!.lab_id + '/preview', { actions: executionActions, dc_gain: dcGain, frequency_gain: frequencyGain }); setPreview(result.preview); setSuccess('预览是用当前同一帧信号实际重算的结果；尚未写入正式执行状态。') })
  const execute = () => run(async () => { const next = await versionedPost(stagePath + '/' + lab!.lab_id + '/execute', { actions: executionActions, dc_gain: dcGain, frequency_gain: frequencyGain }); setLab(next); setPreview(null); setStage(4); setSuccess('补偿已执行并记录逐步 BER、残余偏置和频偏。') })
  const validate = () => run(async () => { const next = await requestJson<Lab>(stagePath + '/' + lab!.lab_id + '/validate', { checks: selectedChecks }); setLab(next); setStage(5); setSuccess('校验指标已按刚才的执行结果重新计算。') })
  const submit = () => run(async () => { await requestJson<Lab>(stagePath + '/' + lab!.lab_id + '/analysis', analysisDraft); const result = await requestJson<Record<string, unknown>>(stagePath + '/' + lab!.lab_id + '/submit', {}); setSubmission(result); setLab(await call<Lab>(stagePath + '/' + lab!.lab_id)); setSuccess('实验已提交，评分由服务端依据本轮仿真和完整操作记录计算。') })
  const markRegion = (regionId: number) => setMarks(previous => { const key = previous.some(mark => mark.region_id === regionId && mark.fault_type === faultType); return key ? previous.filter(mark => !(mark.region_id === regionId && mark.fault_type === faultType)) : [...previous, { region_id: regionId, fault_type: faultType }] })
  const exportCsv = () => {
    if (!lab) return
    const rows = ['symbol_index,I,Q,abs_r']
    for (let i = 0; i < lab.signal.i.length; i += 1) { const iv = lab.signal.i[i]; const qv = lab.signal.q[i]; rows.push([i, iv, qv, Math.hypot(iv, qv)].join(',')) }
    const blob = new Blob(['\uFEFF' + rows.join('\n')], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob); const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'stage05-' + lab.lab_id + '-iq.csv'; anchor.click(); URL.revokeObjectURL(url)
  }
  if (!lab) return <section className="sp-empty"><div className="sp-spinner" />正在恢复实验帧…</section>

  return <>
    <section className="sp-exp-heading"><div><div className="sp-breadcrumb"><a href="#/student">实验大厅</a><span>/</span><span>Stage 05</span></div><h1>{lab.title}</h1><p>{lab.objective}</p></div><div className="sp-exp-side"><span className={'sp-mode-pill ' + mode}>{mode === 'practice' ? '练习模式' : '作业模式'}</span><span>{mode === 'assignment' ? '剩余提交 ' + lab.submissions_remaining + ' 次' : '练习数据可重置'}</span><span>{lab.best_assignment_score !== null ? '作业最高 ' + lab.best_assignment_score.toFixed(1) : '当前得分：尚未提交'}</span><button className="sp-link-button" onClick={exportCsv} type="button"><Icon name="download" />导出完整 I/Q 帧</button></div></section>
    <div className="sp-progress-track" aria-label={'已完成 ' + lab.completed_stages.length + ' 个阶段'}><span style={{ width: (lab.completed_stages.length * 20) + '%' }} /></div>
    {lab.mode === 'practice' && <div role="status" className="sp-alert info">
      {lab.execution ? (lab.plan_version ? '已执行方案 v' + lab.plan_version + '，本次方案已冻结。' : '历史记录未标注版本')
        : lab.plan_version ? '当前方案 v' + lab.plan_version + '，执行前可返回修订。'
        : !lab.observation && lab.plan_versions?.length ? '请先更新观察，再保存方案'
        : lab.observation ? '已记录观察，请保存方案。' : '请测量并记录观察。'}
    </div>}
    <nav className="sp-phase-nav" aria-label="五阶段实验流程">{stages.map((title, index) => { const n = index + 1; const done = lab.completed_stages.includes(n); const blocked = !accessible[index] || (lab.mode === 'practice' && !!lab.execution && n <= 3); return <button key={title} className={(stage === n ? 'current ' : '') + (done ? 'done' : '')} type="button" onClick={() => { if (!blocked) setStage(n) }} disabled={blocked} aria-current={stage === n ? 'step' : undefined} aria-label={title + (blocked ? '，请先完成前序阶段' : done ? '，已完成，可查看' : '')}><span className="sp-phase-number">{done ? '✓' : '0' + n}</span><span className="sp-phase-title">{title}</span><span className="sp-phase-state">{done ? '已记录' : blocked ? '待解锁' : stage === n ? '进行中' : '可进入'}</span></button> })}</nav>
    {loading && <div className="sp-inline-progress" role="status"><span />正在计算当前实验数据…</div>}
    <div className="sp-workbench-layout"><aside className="sp-task-rail"><div className="sp-task-head"><span className="sp-overline">当前阶段 · 0{stage}</span><h2>{stages[stage - 1]}</h2></div><p>{['浏览整帧接收信号，测量 I/Q 特征并标注异常区段。标记是你的判断，阶段分数会同时考察覆盖率和误报。', '把证据转成一套可解释的处理决定：识别故障组合，选估计器、补偿方案、引用证据并说明风险。', '确定实际补偿动作和顺序，配置增益；先预演，再把操作真正应用到整帧。', '选择至少两项独立指标，检查实际 BER、残余故障、星座误差与重放一致性。', '根据本轮测量和校验写下诊断、质量变化、取舍、残余问题与结论。'][stage - 1]}</p><div className="sp-task-params"><div><span>信号帧</span><strong>{lab.n_symbols.toLocaleString()} symbols</strong></div><div><span>信噪比</span><strong>{lab.eb_n0_db} dB</strong></div><div><span>初始误码</span><strong>{lab.before.n_errors} / {lab.before.n_bits}</strong></div></div>
      {mode === 'practice' && <div className="sp-hint-box"><button type="button" onClick={() => hintVisible ? setHintVisible(false) : void fetchHint()} aria-expanded={hintVisible}><span>练习提示</span><span>{hintVisible ? '收起' : '按需查看'}</span></button>{hintVisible && <ul>{hint.map((line, index) => <li key={index}>{line}</li>)}</ul>}</div>}
      <div className="sp-rubric"><div className="sp-rubric-title"><strong>评分构成</strong><span>100 分</span></div>{[['问题诊断', 30], ['方案决策', 25], ['操作顺序', 10], ['结果质量', 25], ['分析结论', 10]].map(([title, score]) => <div className="sp-rubric-line" key={title}><span>{title}</span><strong>{score}</strong></div>)}<p>评分支持部分得分，按误报、漏检、实际补偿效果及操作证据综合计算。</p></div>
      <div className="sp-rail-actions"><a href="#/student">返回实验大厅 <span>→</span></a>{mode === 'practice' && <button type="button" onClick={() => window.confirm('重新生成练习帧将开始一个新的练习回合；当前练习仍保留在历史记录中。继续吗？') && startLab('practice')}>重置为新练习帧</button>}</div>
    </aside>
    <section className="sp-lab-workspace" aria-live="polite">
      {stage === 1 && <StageDiagnosis lab={lab} mode={mode} tools={tools} setTools={setTools} measure={measure} faultType={faultType} setFaultType={setFaultType} marks={marks} markRegion={markRegion} note={observationNote} setNote={setObservationNote} feedback={practiceFeedback?.lab_id === lab.lab_id ? practiceFeedback : null} save={saveDiagnosis} loading={loading} dataPage={dataPage} setDataPage={setDataPage} />}
      {stage === 2 && <StageDecision lab={lab} diagnosed={diagnosed} setDiagnosed={setDiagnosed} noFaultSelected={noFaultSelected} setNoFaultSelected={setNoFaultSelected} dcEstimator={dcEstimator} setDcEstimator={setDcEstimator} frequencyEstimator={frequencyEstimator} setFrequencyEstimator={setFrequencyEstimator} plannedActions={plannedActions} setPlannedActions={setPlannedActions} evidenceRefs={evidenceRefs} setEvidenceRefs={setEvidenceRefs} risks={riskAcknowledgements} setRisks={setRiskAcknowledgements} rationale={rationale} setRationale={setRationale} save={savePlan} loading={loading} />}
      {stage === 3 && <StageExecution lab={lab} actions={executionActions} setActions={setExecutionActions} dcGain={dcGain} setDcGain={setDcGain} frequencyGain={frequencyGain} setFrequencyGain={setFrequencyGain} preview={preview} previewRun={previewRun} execute={execute} loading={loading} />}
      {stage === 4 && <StageValidation lab={lab} selected={selectedChecks} setSelected={setSelectedChecks} validate={validate} loading={loading} />}
      {stage === 5 && <StageAnalysis lab={lab} draft={analysisDraft} setDraft={setAnalysisDraft} submit={submit} loading={loading} submission={submission} />}
    </section></div>
  </>
}

function StageDiagnosis({ lab, tools, setTools, measure, faultType, setFaultType, marks, markRegion, note, setNote, feedback, mode, save, loading, dataPage, setDataPage }: {
  lab: Lab; tools: string[]; setTools: Dispatch<SetStateAction<string[]>>; measure: () => void; faultType: Fault; setFaultType: Dispatch<SetStateAction<Fault>>
  marks: { region_id: number; fault_type: Fault }[]; markRegion: (id: number) => void; note: string; setNote: Dispatch<SetStateAction<string>>
  feedback: { lab_id: string; correct_marks: number; incorrect_marks: number; missed_marks: number; identified_faults: string[]; false_positive_details: PracticeMarkDetail[]; missed_mark_details: PracticeMarkDetail[] } | null; mode: Mode
  save: () => void; loading: boolean; dataPage: number; setDataPage: Dispatch<SetStateAction<number>>
}) {
  const pageSize = 16; const pageCount = Math.ceil(lab.signal.i.length / pageSize); const first = dataPage * pageSize
  const waveform = useMemo(() => { const stride = Math.max(1, Math.ceil(lab.signal.i.length / 220)); const iValues = lab.signal.i.filter((_, index) => index % stride === 0); const qValues = lab.signal.q.filter((_, index) => index % stride === 0); const peak = Math.max(0.5, ...iValues.map(Math.abs), ...qValues.map(Math.abs)); const line = (values: number[]) => values.map((v, n) => (n ? 'L' : 'M') + ' ' + (15 + n * 570 / Math.max(values.length - 1, 1)) + ' ' + (90 - v / peak * 70)).join(' '); return { i: line(iValues), q: line(qValues) } }, [lab.signal.i, lab.signal.q])
  const constellation = lab.signal.constellation.slice(0, 256)
  return <div className="sp-stage-content"><div className="sp-stage-title"><div><p className="sp-overline">信号诊断 · 实测数据</p><h2>先看波形，再下判断。</h2><p>同一组 4096 个接收符号贯穿本轮。测量结果仅揭示观测证据，不会代替你的故障判断。</p></div><span className="sp-data-tag">本帧 · {lab.n_symbols.toLocaleString()} symbols</span></div>
    <section className="sp-instrument-panel"><div className="sp-instrument-heading"><div><h3>I/Q 接收波形</h3><p>全部采样参与计算；图中为便于显示而抽取的波形点。</p></div><span className="sp-instrument-legend"><i className="i-mark" />I 路 <i className="q-mark" />Q 路</span></div><ChartFrame title="复基带时域观测" xLabel="符号序号（0—4095）" yLabel="归一化幅度" description={'同帧初始 BER ' + lab.before.n_errors + ' / ' + lab.before.n_bits + '；参考值由固定发送比特和噪声生成。'} className="sp-wave-chart"><svg viewBox="0 0 600 180" role="img" aria-label="本次接收数据 I 路与 Q 路波形"><line x1="12" y1="90" x2="590" y2="90" className="sp-chart-axis" /><path d={waveform.i} className="sp-chart-i" /><path d={waveform.q} className="sp-chart-q" /></svg></ChartFrame>
      <div className="sp-measure-tools"><div><strong>选择测量工具</strong><p>主动运行工具，获得对应估计值和证据。</p></div>{[['i_mean', 'I 路统计量'], ['iq_balance', 'I/Q 平衡'], ['phase_spectrum', '相位 / 频谱']].map(([id, title]) => <label className="sp-check-chip" key={id}><input type="checkbox" checked={tools.includes(id)} onChange={() => setTools(previous => toggle(previous, id))} />{title}</label>)}<button className="sp-secondary" onClick={measure} disabled={loading || !tools.length}>{loading ? '测量中…' : '运行所选测量'}</button></div>
      {Object.keys(lab.measurements).length > 0 && <div className="sp-measure-results"><h4>本帧的实测证据</h4><div>{lab.measurements.i_mean && <article><span>I 路均值 ± 标准误差</span><strong>{formatNumber(Number(lab.measurements.i_mean.value), 6)} ± {formatNumber(Number(lab.measurements.i_mean.standard_error), 6)}</strong></article>}{lab.measurements.iq_balance && <article><span>I/Q 均值</span><strong>{formatNumber(Number(lab.measurements.iq_balance.mean_i), 5)} / {formatNumber(Number(lab.measurements.iq_balance.mean_q), 5)}</strong></article>}{lab.measurements.phase_spectrum && <article><span>频偏估计 FFT / 相位斜率</span><strong>{formatNumber(Number(lab.measurements.phase_spectrum.fft_epsilon_hat), 6)} / {formatNumber(Number(lab.measurements.phase_spectrum.phase_slope_epsilon_hat), 6)}</strong></article>}</div></div>}
    </section>
    <div className="sp-observe-grid"><section className="sp-instrument-panel sp-region-panel"><div className="sp-instrument-heading"><div><h3>区段异常标记</h3><p>选中类型后，点击区段切换标记；重复点击可撤销。</p></div><span>{marks.length} 项标记</span></div><div className="sp-fault-switch"><button type="button" className={faultType === 'dc_offset' ? 'selected dc' : ''} onClick={() => setFaultType('dc_offset')}>I 路偏置疑点</button><button type="button" className={faultType === 'frequency_offset' ? 'selected freq' : ''} onClick={() => setFaultType('frequency_offset')}>相位旋转疑点</button></div><div className="sp-region-list">{lab.regions.map(region => { const ownMarks = marks.filter(mark => mark.region_id === region.region_id); const chosen = ownMarks.some(mark => mark.fault_type === faultType); return <button type="button" key={region.region_id} className={'sp-region-row ' + (chosen ? 'marked' : '')} onClick={() => markRegion(region.region_id)} aria-pressed={chosen}><span className="sp-region-check">{chosen ? '✓' : String(region.region_id + 1).padStart(2, '0')}</span><span className="sp-region-label">区段 {String(region.region_id + 1).padStart(2, '0')}<small>n = {region.symbol_start}–{region.symbol_end_exclusive - 1}</small></span><span className="sp-region-value">μI {formatNumber(region.mean_i, 3)}<small>μQ {formatNumber(region.mean_q, 3)}</small></span><span className="sp-region-value">RMS {formatNumber(region.rms, 3)}<small>相位斜率 {formatNumber(region.phase_slope_estimate, 4)}</small></span><span className="sp-region-mark-state">{ownMarks.length ? ownMarks.map(mark => mark.fault_type === 'dc_offset' ? 'DC' : 'FREQ').join(' · ') : '待分析'}</span></button> })}</div><p className="sp-hint-inline">区段均值受比特序列与噪声影响。单一区段的波动不等于故障，比较跨区段的一致趋势。</p></section>
      <section className="sp-instrument-panel sp-constellation-panel"><div className="sp-instrument-heading"><div><h3>接收星座</h3><p>真实 I/Q 点位 · {constellation.length} 点显示</p></div></div><svg className="sp-constellation" viewBox="0 0 240 200" role="img" aria-label="本帧接收信号 I/Q 星座"><line x1="8" y1="100" x2="232" y2="100" className="sp-chart-axis"/><line x1="120" y1="8" x2="120" y2="192" className="sp-chart-axis"/>{constellation.map((point, index) => <circle key={index} cx={120 + point.i * 42} cy={100 - point.q * 42} r="2.1" className={point.i > 0 ? 'sp-dot-i' : 'sp-dot-q'} />)}</svg><div className="sp-constellation-caption"><span>±1 为 BPSK 理想 I 路符号</span><span>接收偏置与载波漂移会改变簇形态</span></div></section></div>
    <section className="sp-instrument-panel sp-raw-panel"><div className="sp-instrument-heading"><div><h3>原始采样记录</h3><p>浏览完整 I/Q 帧；每行均为本次服务端生成的原始接收数据。</p></div><span className="sp-page-count">第 {dataPage + 1} / {pageCount} 页 · 共 {lab.signal.i.length.toLocaleString()} 个样本</span></div><div className="sp-table-scroll"><table className="sp-data-table"><thead><tr><th>符号索引</th><th>I 路幅度</th><th>Q 路幅度</th><th>模值 |r|</th></tr></thead><tbody>{lab.signal.i.slice(first, first + pageSize).map((iv, index) => { const qv = lab.signal.q[first + index]; return <tr key={first + index}><th scope="row">{first + index}</th><td>{formatNumber(iv, 7)}</td><td>{formatNumber(qv, 7)}</td><td>{formatNumber(Math.hypot(iv, qv), 7)}</td></tr> })}</tbody></table></div><div className="sp-table-pager"><button type="button" className="sp-secondary" disabled={!dataPage} onClick={() => setDataPage(value => Math.max(0, value - 1))}>上一页</button><button type="button" className="sp-secondary" disabled={dataPage + 1 >= pageCount} onClick={() => setDataPage(value => Math.min(pageCount - 1, value + 1))}>下一页</button></div></section>
    {feedback && mode === 'practice' && <div className="sp-alert info" role="status"><strong>练习诊断反馈</strong><p>正确区段 {feedback.correct_marks}，误标 {feedback.incorrect_marks}，漏标 {feedback.missed_marks}。</p>{feedback.false_positive_details.length > 0 && <p>误判原因：{feedback.false_positive_details.map(item => `区段 ${String(item.region_id + 1).padStart(2, '0')} · ${item.fault_type === 'dc_offset' ? 'I 路 DC' : '载波频偏'}：${item.reason}`).join('；')}</p>}{feedback.missed_mark_details.length > 0 && <p>漏检原因：{feedback.missed_mark_details.map(item => `区段 ${String(item.region_id + 1).padStart(2, '0')} · ${item.fault_type === 'dc_offset' ? 'I 路 DC' : '载波频偏'}：${item.reason}`).join('；')}</p>}<small>作业模式不会显示这些参考标签。</small></div>}
    <label className="sp-field"><span>诊断记录 <small>至少 10 个字；说明你依据哪些区段、测量结果作出判断。</small></span><textarea rows={3} value={note} onChange={event => setNote(event.target.value)} placeholder="例如：I 路均值在多个区段持续偏移；相位斜率也呈现稳定趋势，因此怀疑存在……" /></label>
    <div className="sp-stage-actions"><span>数据与标注会保存到本轮实验日志中。</span><button className="sp-primary" type="button" disabled={loading || note.trim().length < 10 || Object.keys(lab.measurements).length === 0} onClick={save}>{lab.observation ? '更新诊断并继续' : '记录判断 · 进入方案决策'}<span>→</span></button></div>
  </div>
}

function OrderControls({ value, setValue }: { value: Action[]; setValue: Dispatch<SetStateAction<Action[]>> }) {
  return <ol className="sp-operation-list">{value.map((id, index) => { const item = actions.find(row => row.id === id)!; return <li key={id}><span className="sp-operation-order">{index + 1}</span><span><strong>{item.title}</strong><small>{item.description}</small></span><div className="sp-order-buttons"><button type="button" aria-label={'将 ' + item.title + ' 上移'} disabled={index === 0} onClick={() => { const next = [...value]; [next[index - 1], next[index]] = [next[index], next[index - 1]]; setValue(next) }}>↑</button><button type="button" aria-label={'将 ' + item.title + ' 下移'} disabled={index === value.length - 1} onClick={() => { const next = [...value]; [next[index + 1], next[index]] = [next[index], next[index + 1]]; setValue(next) }}>↓</button><button type="button" className="sp-remove-step" aria-label={'从方案移除 ' + item.title} onClick={() => setValue(value.filter(action => action !== id))}>×</button></div></li> })}</ol>
}

function StageDecision({ lab, diagnosed, setDiagnosed, noFaultSelected, setNoFaultSelected, dcEstimator, setDcEstimator, frequencyEstimator, setFrequencyEstimator, plannedActions, setPlannedActions, evidenceRefs, setEvidenceRefs, risks, setRisks, rationale, setRationale, save, loading }: {
  lab: Lab; diagnosed: Fault[]; setDiagnosed: Dispatch<SetStateAction<Fault[]>>; noFaultSelected: boolean; setNoFaultSelected: Dispatch<SetStateAction<boolean>>; dcEstimator: string; setDcEstimator: Dispatch<SetStateAction<string>>
  frequencyEstimator: string; setFrequencyEstimator: Dispatch<SetStateAction<string>>; plannedActions: Action[]; setPlannedActions: Dispatch<SetStateAction<Action[]>>
  evidenceRefs: string[]; setEvidenceRefs: Dispatch<SetStateAction<string[]>>; risks: string[]; setRisks: Dispatch<SetStateAction<string[]>>
  rationale: string; setRationale: Dispatch<SetStateAction<string>>; save: () => void; loading: boolean
}) {
  return <div className="sp-stage-content"><div className="sp-stage-title"><div><p className="sp-overline">方案选择 · 依据明确</p><h2>把证据变成处理计划。</h2><p>估计器有不同的样本敏感性，补偿步骤有依赖关系。选择你认为合适的处理路径，并说明为什么。</p></div><span className="sp-data-tag">{lab.observation?.marks.length ?? 0} 项个人标记 · {Object.keys(lab.measurements).length} 类测量</span></div>
    <section className="sp-decision-section"><div className="sp-section-label"><span>01</span><div><h3>你认为有哪些故障？</h3><p>判断的是信号中可能存在的故障组合，不需要将不确定性伪装成确定答案。</p></div></div><div className="sp-choice-grid"><label className={'sp-choice-card ' + (diagnosed.length === 0 ? 'selected' : '')}><input type="checkbox" checked={noFaultSelected} onChange={event => { setNoFaultSelected(event.target.checked); if (event.target.checked) setDiagnosed([]) }} /><span><strong>无明显故障</strong><small>初始 BER 或 I/Q 变化可能来自有限样本与 AWGN。</small></span></label><label className={'sp-choice-card ' + (diagnosed.includes('dc_offset') ? 'selected' : '')}><input type="checkbox" checked={diagnosed.includes('dc_offset')} onChange={() => { setNoFaultSelected(false); setDiagnosed(previous => toggle(previous, 'dc_offset')) }} /><span><strong>I 路 DC 偏置</strong><small>接收信号基线平移；均值估计可能受比特不平衡影响。</small></span></label><label className={'sp-choice-card ' + (diagnosed.includes('frequency_offset') ? 'selected' : '')}><input type="checkbox" checked={diagnosed.includes('frequency_offset')} onChange={() => { setNoFaultSelected(false); setDiagnosed(previous => toggle(previous, 'frequency_offset')) }} /><span><strong>载波频率偏移</strong><small>符号相位逐步旋转；必须在 ±0.25 cycles/symbol 的无歧义范围内估计。</small></span></label></div><p className="sp-inline-metric">诊断依据摘要：I 路均值 {lab.measurements.i_mean ? formatNumber(Number(lab.measurements.i_mean.value), 5) : '尚未测量'} · 初始实测 BER {formatBer(lab.before.ber)}</p></section>

    <section className="sp-decision-section"><div className="sp-section-label"><span>02</span><div><h3>为每类问题选择估计方法</h3><p>估计误差会传递到补偿结果；未选择的故障仍可能残留。</p></div></div><div className="sp-estimator-grid"><label className="sp-select-field"><span>DC 估计器</span><select value={dcEstimator} required onChange={event => setDcEstimator(event.target.value)}><option value="" disabled>选择 DC 估计器</option><option value="mean">算术均值 · 使用全部 I 路样本</option><option value="trimmed_mean">10% 截尾均值 · 降低尾部样本影响</option><option value="median">中位数 · 对称噪声下的稳健位置估计</option></select><small>统计估计不等于已知真实偏移；噪声、数据分布与频偏都会影响它。</small></label><label className="sp-select-field"><span>载波频偏估计器</span><select value={frequencyEstimator} required onChange={event => setFrequencyEstimator(event.target.value)}><option value="" disabled>选择频偏估计器</option><option value="fft">平方信号 FFT 峰值法</option><option value="phase_slope">平方信号解缠相位斜率法</option></select><small>选择不同估计器后，后续补偿参数和残余误差会按其实际输出变化。</small></label></div></section>

    <section className="sp-decision-section"><div className="sp-section-label"><span>03</span><div><h3>拟采用哪些补偿动作？</h3><p>允许不补偿或只补偿一个故障；未处理的故障将保留在实际结果里。</p></div></div><div className="sp-action-candidates">{actions.map(item => { const chosen = plannedActions.includes(item.id); return <label className={'sp-action-choice ' + (chosen ? 'selected' : '')} key={item.id}><input type="checkbox" checked={chosen} onChange={() => setPlannedActions(previous => toggle(previous, item.id))} /><span className="sp-action-check">{chosen ? '✓' : '+'}</span><span><strong>{item.title}</strong><small>{item.description}</small></span><span className="sp-action-condition">{item.id === 'derotate' ? '需要频偏估计' : '需要 DC 估计'}</span></label> })}</div><OrderControls value={plannedActions} setValue={setPlannedActions} /></section>

    <section className="sp-decision-section"><div className="sp-section-label"><span>04</span><div><h3>引用观测证据并说明方案理由</h3><p>指出依据与限制；风险确认会参与方案合理性计分。</p></div></div><div className="sp-tag-group"><strong>方案依据</strong>{[['i_mean', 'I 路均值'], ['iq_balance', 'I/Q 平衡'], ['phase_spectrum', '相位 / 频谱'], ['initial_ber', '初始 BER'], ['region_table', '区段统计']].map(([id, title]) => <label className="sp-check-chip" key={id}><input type="checkbox" checked={evidenceRefs.includes(id)} onChange={() => setEvidenceRefs(previous => toggle(previous, id))} />{title}</label>)}</div><div className="sp-tag-group"><strong>方案风险与假设</strong>{[['finite_sample', '有限样本波动'], ['estimator_bias', '估计器偏差'], ['uncompensated_fault', '单项补偿可能留有另一故障'], ['frequency_aliasing', '频偏无歧义范围']].map(([id, title]) => <label className="sp-check-chip" key={id}><input type="checkbox" checked={risks.includes(id)} onChange={() => setRisks(previous => toggle(previous, id))} />{title}</label>)}</div><label className="sp-field"><span>决策理由 <small>至少 20 字；描述为何选此估计器、方案和顺序，预期副作用是什么。</small></span><textarea rows={4} value={rationale} onChange={event => setRationale(event.target.value)} placeholder="结合你标记的区段、均值与相位证据，说明所选方法的适用性，以及剩余风险……" /></label></section>
    <div className="sp-stage-actions"><span>服务端评分会比较你的故障判断与实际仿真，并保留部分得分。</span><button className="sp-primary" onClick={save} disabled={loading || rationale.trim().length < 20 || !evidenceRefs.length || !dcEstimator || !frequencyEstimator || (diagnosed.length === 0 && !noFaultSelected)}>{loading ? '正在保存…' : lab.plan ? '更新方案 · 进入实际执行' : '提交方案 · 进入实际执行'}<span>→</span></button></div>
  </div>
}

function StageExecution({ lab, actions: chosen, setActions, dcGain, setDcGain, frequencyGain, setFrequencyGain, preview, previewRun, execute, loading }: {
  lab: Lab; actions: Action[]; setActions: Dispatch<SetStateAction<Action[]>>
  dcGain: number; setDcGain: Dispatch<SetStateAction<number>>; frequencyGain: number; setFrequencyGain: Dispatch<SetStateAction<number>>
  preview: Execution | null; previewRun: () => void; execute: () => void; loading: boolean
}) {
  return <div className="sp-stage-content"><div className="sp-stage-title"><div><p className="sp-overline">实际执行 · 处理同一接收帧</p><h2>配置补偿，然后看它真正改变了什么。</h2><p>动作顺序、估计器和增益直接作用于本轮的 4096 个复基带样本；过补偿、欠补偿和错误次序都会保留在结果中。</p></div><span className="sp-data-tag">方案：{lab.plan?.actions.length ?? 0} 项动作</span></div>
    <section className="sp-decision-section"><div className="sp-section-label"><span>01</span><div><h3>组装操作序列</h3><p>勾选运行的动作，再使用上下键移动执行顺序。</p></div></div><div className="sp-action-candidates">{actions.map(item => { const selected = chosen.includes(item.id); return <label className={'sp-action-choice ' + (selected ? 'selected' : '')} key={item.id}><input type="checkbox" checked={selected} onChange={() => setActions(previous => toggle(previous, item.id))} /><span className="sp-action-check">{selected ? '✓' : '+'}</span><span><strong>{item.title}</strong><small>{item.description}</small></span></label> })}</div><OrderControls value={chosen} setValue={setActions} /><div className="sp-order-note"><strong>顺序敏感：</strong>联合故障时先去除 DC 可降低其对平方信号频偏估计的影响。反向顺序会实际使用受 DC 污染的估计结果。</div></section>
    <section className="sp-decision-section"><div className="sp-section-label"><span>02</span><div><h3>配置处理增益</h3><p>增益 1 表示应用完整估计值；低于 1 欠补偿，高于 1 可能过补偿。</p></div></div><div className="sp-gain-grid">{chosen.includes('remove_dc') && <label className="sp-gain-control"><span>DC 扣除增益 <strong>{dcGain.toFixed(2)}×</strong></span><input type="range" min="0" max="1.5" step="0.05" value={dcGain} onChange={event => setDcGain(Number(event.target.value))} /><div><span>0 · 保留偏置</span><span>1.5 · 允许过补偿</span></div></label>}{chosen.includes('derotate') && <label className="sp-gain-control"><span>频偏补偿增益 <strong>{frequencyGain.toFixed(2)}×</strong></span><input type="range" min="0" max="1.5" step="0.05" value={frequencyGain} onChange={event => setFrequencyGain(Number(event.target.value))} /><div><span>0 · 不作旋转</span><span>1.5 · 允许过补偿</span></div></label>}{!chosen.length && <p className="sp-order-note">当前为空操作序列。执行后接收帧将保持原样，可用于判断“不补偿”在本帧的真实得分与质量。</p>}</div></section>
    <div className="sp-stage-actions sp-execution-actions"><button className="sp-secondary" onClick={previewRun} disabled={loading}>{loading ? '计算预演…' : '预演当前方案'}</button><button className="sp-primary" onClick={execute} disabled={loading}>{loading ? '正在处理整帧…' : lab.execution ? '再次执行并覆盖当前结果' : '执行补偿并记录结果'}<span>→</span></button></div>
    {(preview || lab.execution) && <ExecutionReport execution={preview ?? lab.execution!} title={preview ? '执行前预演' : '已保存的实际执行结果'} />}
    {preview && <div className="sp-stage-actions"><span>预演不会覆盖正式结果；正式执行后才能开始结果校验。</span><button className="sp-primary" onClick={execute} disabled={loading}>确认此参数并执行<span>→</span></button></div>}
  </div>
}

function ExecutionReport({ execution, title }: { execution: Execution; title: string }) {
  return <section className="sp-execution-report"><div className="sp-report-heading"><div><span className="sp-overline">{title}</span><h3>信号处理质量报告</h3></div><span className="sp-data-tag">{execution.actions.map(id => actions.find(row => row.id === id)?.title ?? '无操作').join(' → ') || '空操作'}</span></div><div className="sp-result-metrics"><article><span>补偿前 BER</span><strong>{formatBer(execution.before.ber)}</strong><small>{execution.before.n_errors} / {execution.before.n_bits} errors</small></article><article className={execution.after.ber <= execution.before.ber ? 'positive' : 'negative'}><span>处理后 BER</span><strong>{formatBer(execution.after.ber)}</strong><small>{execution.after.n_errors} / {execution.after.n_bits} errors</small></article><article><span>残留 DC 均值</span><strong>{formatNumber(execution.residual_dc_i, 6)}</strong><small>I 路幅度单位</small></article><article><span>残余频偏估计</span><strong>{formatNumber(execution.residual_frequency_fft, 6)}</strong><small>cycles / symbol</small></article><article><span>星座 EVM · RMS</span><strong>{formatNumber(execution.constellation_evm_rms, 5)}</strong><small>归一化误差幅度</small></article></div><div className="sp-step-report"><strong>逐项执行记录</strong>{execution.steps.length ? execution.steps.map((step, index) => <div key={step.operation}><span className="sp-operation-order">{index + 1}</span><span>{step.label}<small>{step.operation === 'remove_dc' ? '估计值 ' + formatNumber(step.parameters.dc_hat) + ' · 增益 ' + formatNumber(step.parameters.gain, 2) : '估计值 ' + formatNumber(step.parameters.epsilon_hat) + ' · 增益 ' + formatNumber(step.parameters.gain, 2)}</small></span><b>BER {formatBer(step.metrics.ber)} · {step.metrics.n_errors} errors</b></div>) : <p>没有补偿动作；当前接收帧按原始链路数据计算。</p>}</div></section>
}

function StageValidation({ lab, selected, setSelected, validate, loading }: { lab: Lab; selected: string[]; setSelected: Dispatch<SetStateAction<string[]>>; validate: () => void; loading: boolean }) {
  const execution = lab.execution!
  return <div className="sp-stage-content"><div className="sp-stage-title"><div><p className="sp-overline">结果校验 · 证据独立</p><h2>选定检验，验证你的结果。</h2><p>每项校验会重新读取本轮已执行结果并判定阈值；不同指标检验的是不同链路性质。</p></div><span className="sp-data-tag">{selected.length} 项已选 · 至少 2 项</span></div><section className="sp-decision-section"><div className="sp-validation-list">{checks.map(check => { const result = lab.validation?.results.find(item => item.check === check.id); const chosen = selected.includes(check.id); return <label className={'sp-validation-row ' + (chosen ? 'selected' : '')} key={check.id}><input type="checkbox" checked={chosen} onChange={() => setSelected(previous => toggle(previous, check.id))} /><span className="sp-validation-copy"><strong>{check.title}</strong><small>{check.description}</small></span><span className={'sp-validation-result ' + (result ? result.passed ? 'pass' : 'fail' : '')}>{result ? result.passed ? '通过' : '未通过' : '待运行'}</span>{result && <span className="sp-validation-value">{String(result.before_ber !== undefined ? formatBer(Number(result.after_ber)) : result.residual_dc_i !== undefined ? formatNumber(Number(result.residual_dc_i), 5) : result.residual_frequency !== undefined ? formatNumber(Number(result.residual_frequency), 6) : result.evm_rms !== undefined ? formatNumber(Number(result.evm_rms), 5) : result.deterministic_replay === true ? '逐样本一致' : result.deterministic_replay === false ? '不一致' : '')}</span>}</label> })}</div></section>
    <div className="sp-stage-actions"><span>处理后 BER：{formatBer(execution.after.ber)} · 残余 DC：{formatNumber(execution.residual_dc_i, 5)}</span><button className="sp-primary" onClick={validate} disabled={loading || selected.length < 2}>{loading ? '重新检验…' : '运行选中的校验'}<span>→</span></button></div>
    {lab.validation && <section className="sp-validation-summary"><div><strong>校验结果来自当前处理帧</strong><span>{lab.validation.passed_count} / {lab.validation.total_count} 项通过</span></div><p>如果关键指标未通过，可以返回执行阶段调整顺序或增益，然后重新运行校验。已完成的实验数据仍然保留在操作日志中。</p><div className="sp-validation-summary-buttons"><button className="sp-secondary" onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}>查看上方五阶段导航</button><a href="#/grades">查看已提交报告</a></div></section>}
    <ExecutionReport execution={execution} title="当前正式处理结果" />
  </div>
}

const analysisFields: { key: keyof Pick<AnalysisDraft, 'finding_summary' | 'quality_analysis' | 'resolution_analysis' | 'tradeoff_analysis' | 'residual_analysis' | 'conclusion'>; title: string; hint: string; metric: string }[] = [
  { key: 'finding_summary', title: '实验发现', hint: '描述定位到的故障证据及区段特点。', metric: 'before_ber' },
  { key: 'quality_analysis', title: '质量变化分析', hint: '解释 BER、残留量或星座质量实际如何变化。', metric: 'after_ber' },
  { key: 'resolution_analysis', title: '故障解决情况', hint: '区分已处理的故障与仍可能存在的干扰。', metric: 'residual_dc' },
  { key: 'tradeoff_analysis', title: '方案优缺点', hint: '讨论估计器、顺序、增益及其适用条件。', metric: 'constellation_evm' },
  { key: 'residual_analysis', title: '遗留问题与局限', hint: '分析残差、有限样本、噪声或估计偏差。', metric: 'residual_frequency' },
  { key: 'conclusion', title: '实验结论', hint: '给出与数据和校验结果一致的工程判断。', metric: 'after_ber' },
]

function StageAnalysis({ lab, draft, setDraft, submit, loading, submission }: { lab: Lab; draft: AnalysisDraft; setDraft: Dispatch<SetStateAction<AnalysisDraft>>; submit: () => void; loading: boolean; submission: Record<string, unknown> | null }) {
  const execution = lab.execution!
  const outcome = execution.after.ber < execution.before.ber ? 'improved' : execution.after.ber > execution.before.ber ? 'worsened' : 'unchanged'
  const updateField = (key: keyof AnalysisDraft, value: string | string[]) => setDraft(previous => ({ ...previous, [key]: value }))
  const complete = analysisFields.every(field => String(draft[field.key]).trim().length >= 40)
  return <div className="sp-stage-content"><div className="sp-stage-title"><div><p className="sp-overline">实验分析 · 数据支持结论</p><h2>写出能够复核的工程判断。</h2><p>引用你实际得到的结果，分析补偿是否有效、代价是什么、还有哪些残差；不要只复述理论步骤。</p></div><span className="sp-data-tag">{analysisFields.filter(field => String(draft[field.key]).trim().length >= 40).length} / 6 项完整</span></div>
    <ExecutionReport execution={execution} title="你的本轮实测指标" />
    <section className="sp-analysis-quality"><div><span>服务端实测 BER 变化</span><strong className={'outcome-' + outcome}>{formatBer(execution.before.ber)} → {formatBer(execution.after.ber)}</strong></div><label>你的质量判断<select value={draft.quality_change} onChange={event => updateField('quality_change', event.target.value as AnalysisDraft['quality_change'])}><option value="unselected" disabled>先判断误码变化</option><option value="improved">误码质量改善</option><option value="unchanged">误码质量不变</option><option value="worsened">误码质量下降</option></select></label><p>根据本帧实测结果，建议你的分析与之相符；不一致时会在评分中反映，但仍可解释不同质量指标之间的差异。</p></section>
    <div className="sp-analysis-grid">{analysisFields.map((field, index) => <label className="sp-analysis-field" key={field.key}><span className="sp-analysis-number">0{index + 1}</span><span className="sp-analysis-label"><strong>{field.title}</strong><small>{field.hint}</small></span><textarea rows={4} minLength={40} value={draft[field.key]} onChange={event => updateField(field.key, event.target.value)} placeholder={'依据你的实际测量和处理结果撰写……（至少 40 字）'} /><span className={'sp-char-count ' + (draft[field.key].trim().length >= 40 ? 'complete' : '')}>{draft[field.key].trim().length} / 建议至少 40 字</span></label>)}</div>
    <section className="sp-decision-section"><div className="sp-section-label"><span>指标</span><div><h3>引用报告中的实测数字</h3><p>请至少选择三项与你的结论相关的实际指标。</p></div></div><div className="sp-tag-group">{[['before_ber', '补偿前 BER'], ['after_ber', '补偿后 BER'], ['residual_dc', '残余 I 路 DC'], ['residual_frequency', '残余载波频偏'], ['constellation_evm', '星座 EVM']].map(([id, title]) => <label className="sp-check-chip" key={id}><input type="checkbox" checked={draft.metric_refs.includes(id)} onChange={() => updateField('metric_refs', toggle(draft.metric_refs, id))} />{title}</label>)}</div><div className="sp-tag-group"><strong>本次分析的实验局限</strong>{[['finite_sample', '有限样本'], ['awgn', 'AWGN 噪声'], ['estimation_bias', '估计偏差'], ['aliasing', '频偏无歧义区间']].map(([id, title]) => <label className="sp-check-chip" key={id}><input type="checkbox" checked={draft.limitation_tags.includes(id)} onChange={() => updateField('limitation_tags', toggle(draft.limitation_tags, id))} />{title}</label>)}</div></section>
    {submission && <SubmissionReport submission={submission} />}
    <div className="sp-stage-actions"><span>{lab.mode === 'assignment' ? '正式评分政策待批准，提交后不会生成正式数值成绩。' : '练习评分由服务端根据仿真和本轮操作记录计算。'}</span><button className="sp-primary" onClick={submit} disabled={loading || !complete || draft.quality_change === 'unselected' || draft.metric_refs.length < 3 || (lab.mode === 'assignment' && (lab.submissions_remaining ?? 0) <= 0)}>{loading ? '正在保存分析…' : lab.mode === 'assignment' ? '提交作业并检查评分状态' : '提交实验与综合分析'}<span>→</span></button></div>
    {submission && <a className="sp-submission-link" href="#/grades">打开成绩档案，复核评分依据 <span>→</span></a>}
  </div>
}

function PracticeReviewCard({ review }: { review: PracticeReview }) {
  if (!review.actual_fault || !review.paired_clean_metrics) return <p>历史记录缺少完整复核材料，教师复核状态未知。</p>
  const scenarioLabels: Record<string, string> = { none: '无明显故障', dc_offset: 'I 路直流偏置', frequency_offset: '载波频偏', both: 'I 路直流偏置 + 载波频偏' }
  const reviewLabels: Record<string, string> = { WAITING: '教师待复核', APPROVED: '教师已审核', RETURNED: '已退回修改' }
  const reviewLabel = reviewLabels[review.review_status ?? ''] ?? (review.teacher_review_status === 'NOT_REVIEWED' ? '教师待复核' : '教师复核状态未知')
  return <section className="sp-practice-review"><div><span className="sp-overline">练习模式 · 标准故障已公开</span><strong>本帧实际故障：{scenarioLabels[review.actual_fault.scenario] ?? review.actual_fault.scenario}</strong></div><p>实际 DC={review.actual_fault.dc_offset.toFixed(4)}，频偏={review.actual_fault.epsilon.toFixed(5)} cycles/symbol；无故障配对基准 BER={formatBer(review.paired_clean_metrics.ber)}（{review.paired_clean_metrics.n_errors}/{review.paired_clean_metrics.n_bits}）。</p><p>{review.coaching}</p><p><b>综合分析 · 自动评分</b> · {reviewLabel}</p>{review.analysis_explanation && <p>{review.analysis_explanation}</p>}</section>
}

function SubmissionReport({ submission }: { submission: Record<string, unknown> }) {
  const score = submission.dimension_scores as Scores | undefined
  const practice = submission.practice_review as PracticeReview | undefined
  const titles: [keyof Scores, string, number][] = [['problem_diagnosis', '问题诊断', 30], ['solution_decision', '方案决策', 25], ['operation_order', '操作顺序', 10], ['result_quality', '结果质量', 25], ['analysis_conclusion', '分析与统计结论', 10]]
  return <section className="sp-submission-report"><div><span className="sp-overline">提交已保存 · 第 {String(submission.attempt_number)} 次</span><h3>服务端评分回执</h3>{submission.plan_version != null && <p>计分方案 v{String(submission.plan_version)}</p>}</div><strong className="sp-final-score">{Number(submission.total_score).toFixed(1)}<small> / 100</small></strong><div className="sp-score-bars">{score && titles.map(([key, title, max]) => <div key={key}><span>{title}</span><div className="sp-score-track"><i style={{ width: (Number(score[key]) / max * 100) + '%' }} /></div><strong>{Number(score[key]).toFixed(1)} / {max}</strong></div>)}</div><p>本次结论：{String(submission.outcome)} · 历史最高：{Number(submission.best_score).toFixed(1)} 分 · 剩余提交：{submission.submissions_remaining == null ? '不限' : String(submission.submissions_remaining) + ' 次'}</p>{practice && <PracticeReviewCard review={practice} />}</section>
}

function displayGrade(value: unknown) { return typeof value === 'number' && Number.isFinite(value) ? value.toFixed(1) : '待批' }

function Grades({ records, detail, setDetail, call, loading, onRefresh }: { records: Submission[]; detail: Record<string, unknown> | null; setDetail: Dispatch<SetStateAction<Record<string, unknown> | null>>; call: <T>(path: string, init?: RequestInit) => Promise<T>; loading: boolean; onRefresh: () => void }) {
  const [busyId, setBusyId] = useState('')
  const [error, setError] = useState('')
  const requestSequence = useRef(0)
  const open = async (id: string) => { const requestId = ++requestSequence.current; setBusyId(id); setError(''); try { const result = await call<Record<string, unknown>>('/api/student/grades/' + id); if (requestId === requestSequence.current) setDetail(result) } catch (err) { if (requestId === requestSequence.current) setError(textError(err)) } finally { if (requestId === requestSequence.current) setBusyId('') } }
  const closeDetail = () => { requestSequence.current += 1; setBusyId(''); setDetail(null) }
  const dimensionNames: [keyof Scores, string][] = [['problem_diagnosis', '诊断'], ['solution_decision', '决策'], ['operation_order', '顺序'], ['result_quality', '质量'], ['analysis_conclusion', '结论']]
  const practiceReview = detail?.practice_review as PracticeReview | undefined
  return <>
    <section className="sp-page-heading"><div><p className="sp-overline">个人档案 · SUBMISSIONS</p><h1>我的实验成绩</h1><p>练习记录显示服务端评分；作业记录在正式评分政策批准前保持待批。</p></div><button className="sp-secondary" onClick={onRefresh} disabled={loading}>刷新成绩记录</button></section>
    {error && <div className="sp-alert error" role="alert">{error}</div>}
    {!records.length ? <section className="sp-empty-grade"><div className="sp-empty-icon"><Icon name="grade" /></div><h2>这里还没有提交记录</h2><p>完成实验的五个阶段并提交综合分析后，评分维度和历史报告会显示在这里。</p><a className="sp-primary" href="#/student">前往实验大厅 <span>→</span></a></section> : <section className="sp-grade-table-wrap"><div className="sp-table-scroll"><table className="sp-grade-table"><thead><tr><th>实验 / 提交时间</th><th>模式</th><th>次数</th>{dimensionNames.map(([, title]) => <th key={title}>{title}</th>)}<th>本次分数</th><th>最高分</th><th>结果</th><th /></tr></thead><tbody>{records.map((record, index) => <tr key={record.submission_id ?? `${record.lab_id ?? 'legacy'}-${index}`}><td><strong>{record.experiment_name ?? 'Stage05 实验记录'}</strong><small>{record.submitted_at ? new Date(record.submitted_at).toLocaleString('zh-CN', { hour12: false }) : '时间不可用'}</small></td><td><span className={'sp-mode-pill ' + (record.mode ?? 'assignment')}>{record.mode === 'practice' ? '练习' : '作业'}</span></td><td>{record.attempt_number ?? '—'} / {record.attempt_count ?? '—'}</td>{dimensionNames.map(([key]) => <td key={key}>{displayGrade(record.dimension_scores?.[key])}</td>)}<td><strong>{displayGrade(record.total_score)}</strong></td><td>{displayGrade(record.best_score)}</td><td>{record.status === 'POLICY_APPROVAL_PENDING' ? '评分待批' : record.outcome === 'improved' ? '已改善' : record.outcome === 'worsened' ? '有退化' : record.outcome === 'unchanged' ? '无变化' : '状态不可用'}</td><td>{record.submission_id ? <button className="sp-link-button" onClick={() => void open(record.submission_id!)} disabled={busyId === record.submission_id}>{busyId === record.submission_id ? '读取…' : '查看报告'}</button> : '—'}</td></tr>)}</tbody></table></div></section>}
    {detail && <section className="sp-grade-detail"><div className="sp-report-heading"><div><p className="sp-overline">完整提交依据与过程记录</p><h2>{String(detail.experiment_name ?? '历史实验记录')}</h2>{detail.mode === 'practice' && <p>{String(detail.version_label ?? '历史记录未标注版本')}</p>}</div><button className="sp-secondary" onClick={closeDetail}>收起报告</button></div>{detail.status === 'POLICY_APPROVAL_PENDING' && <div className="sp-alert info" role="status">正式评分政策尚未批准。本条记录不展示正式成绩或最高分。</div>}<div className="sp-result-metrics">{dimensionNames.map(([key, title]) => <article key={key}><span>{title}</span><strong>{displayGrade((detail.dimension_scores as { dimensions?: Scores } | null)?.dimensions?.[key])}</strong><small>{detail.status === 'POLICY_APPROVAL_PENDING' ? '评分待批' : '服务端评分维度'}</small></article>)}<article className="positive"><span>总分</span><strong>{displayGrade(detail.total_score)}</strong><small>基于本轮已保存记录</small></article></div>{practiceReview && <PracticeReviewCard review={practiceReview} />}<div className="sp-detail-grid"><section><h3>本轮关键材料</h3><pre>{JSON.stringify({ mode: detail.mode, attempt_number: detail.attempt_number, outcome: detail.outcome, submitted_at: detail.submitted_at, observation: (detail.snapshot as Record<string, unknown> | null)?.observation, measurements: (detail.snapshot as Record<string, unknown> | null)?.measurements, decision_plan: (detail.snapshot as Record<string, unknown> | null)?.decision_plan, execution: (detail.snapshot as Record<string, unknown> | null)?.execution, validation: (detail.snapshot as Record<string, unknown> | null)?.validation, analysis: (detail.snapshot as Record<string, unknown> | null)?.analysis, score: (detail.snapshot as Record<string, unknown> | null)?.score }, null, 2)}</pre>{detail.mode === 'assignment' ? <p className="sp-private-frame-note">作业模式只展示公开实验材料与学生操作记录。</p> : <details className="sp-capture-details"><summary>展开完整初始数据帧</summary><pre>{JSON.stringify((detail.snapshot as Record<string, unknown> | null)?.initial_data ?? {}, null, 2)}</pre></details>}</section><section><h3>时间有序的操作日志</h3><ol className="sp-event-log">{(Array.isArray(detail.operation_log) ? detail.operation_log as { action?: string; payload?: unknown; at?: string }[] : []).map((event, index) => <li key={index}><span>{event.at ? new Date(event.at).toLocaleString('zh-CN', { hour12: false }) : '时间不可用'}</span><strong>{event.action ?? '历史操作'}</strong><details className="sp-event-details"><summary>展开本条载荷</summary><pre>{JSON.stringify(event.payload ?? {}, null, 2)}</pre></details></li>)}</ol></section></div></section>}
  </>
}

function Account({ student, requestJson, loading, run, newPassword, setNewPassword, password, setPassword, setSuccess }: { student: Student; requestJson: <T>(path: string, body: unknown, method?: string) => Promise<T>; loading: boolean; run: (operation: () => Promise<void>) => Promise<void>; newPassword: string; setNewPassword: Dispatch<SetStateAction<string>>; password: string; setPassword: Dispatch<SetStateAction<string>>; setSuccess: Dispatch<SetStateAction<string>> }) {
  const change = () => run(async () => { const result = await requestJson<{ student: Student }>('/api/student/change-password', { current_password: password, new_password: newPassword }); setPassword(''); setNewPassword(''); setSuccess('密码已更新，当前学生会话已重新签发。') ; void result })
  return <section className="sp-account-page"><div className="sp-page-heading"><div><p className="sp-overline">账号安全 · STUDENT ACCOUNT</p><h1>修改密码</h1><p>更换密码不影响已保存的实验帧、操作记录和历史评分。</p></div></div><div className="sp-account-layout"><aside className="sp-account-identity"><span className="sp-avatar large">{student.display_name.slice(0, 1)}</span><p className="sp-overline">当前登录学生</p><h2>{student.display_name}</h2><span>{student.student_id}</span><small>档案创建于 {new Date(student.created_at).toLocaleDateString('zh-CN')}</small></aside><form className="sp-account-form" onSubmit={event => { event.preventDefault(); void change() }}><label>当前密码<input type="password" required autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} /></label><label>新密码<input type="password" required minLength={10} maxLength={128} autoComplete="new-password" value={newPassword} onChange={event => setNewPassword(event.target.value)} /><small>至少 10 个字符；学生账号与实验记录保持不变。</small></label><button className="sp-primary" type="submit" disabled={loading || newPassword.length < 10 || !password}>{loading ? '正在更新…' : '保存新密码'}</button></form></div></section>
}
