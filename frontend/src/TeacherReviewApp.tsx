import { useEffect, useState } from 'react'
import { apiRequest, apiUrl } from './api'
import './StudentPortal.css'

type Teacher = { teacher_id: string; display_name: string; scope_lab_code: string }
type ReviewRow = { submission_id: string; student_id: string; display_name: string; total_score: number; status: string; revision: number; submitted_at: string }
type ReviewDetail = ReviewRow & { snapshot: Record<string, unknown>; review: { status: string; revision: number; reviewed_at?: string } }

export default function TeacherReviewApp() {
  const [teacher, setTeacher] = useState<Teacher | null>(null)
  const [teacherId, setTeacherId] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [password, setPassword] = useState('')
  const [bootstrapToken, setBootstrapToken] = useState('')
  const [records, setRecords] = useState<ReviewRow[]>([])
  const [detail, setDetail] = useState<ReviewDetail | null>(null)
  const [comment, setComment] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const call = <T,>(path: string, init?: RequestInit) => apiRequest<T>(apiUrl(path), { ...init, credentials: 'include' })
  const refresh = async () => { const data = await call<{ records: ReviewRow[] }>('/api/teacher/reviews'); setRecords(data.records) }
  useEffect(() => { call<{ teacher: Teacher }>('/api/teacher/me').then(result => { setTeacher(result.teacher); return refresh() }).catch(() => setTeacher(null)) }, [])
  const submit = async (path: string, body: unknown) => { setLoading(true); setError(''); try { const result = await call<{ teacher: Teacher }>(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }); setTeacher(result.teacher); await refresh() } catch (e) { setError(e instanceof Error ? e.message : '请求失败') } finally { setLoading(false) } }
  const review = async (status: 'APPROVED' | 'RETURNED') => {
    if (!detail) return
    setLoading(true); setError('')
    try { await call(`/api/teacher/reviews/${detail.submission_id}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ status, comment, expected_revision: detail.review.revision, idempotency_key: crypto.randomUUID() }) }); await refresh(); const next = await call<ReviewDetail>(`/api/teacher/reviews/${detail.submission_id}`); setDetail(next); setComment('') } catch (e) { setError(e instanceof Error ? e.message : '复核失败') } finally { setLoading(false) }
  }
  if (!teacher) return <main className="sp-auth-wrap"><section className="sp-auth-panel"><p className="sp-overline">COMMDOC · TEACHER REVIEW</p><h1>教师审核台</h1><p className="sp-auth-copy">教师会话独立于学生会话，审核权限由服务端身份决定。</p><form onSubmit={e => { e.preventDefault(); void submit('/api/teacher/login', { teacher_id: teacherId, password }) }}><label>教师账号<input value={teacherId} onChange={e => setTeacherId(e.target.value)} autoComplete="username" required /></label><label>密码<input type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" required /></label><button className="sp-primary" disabled={loading}>登录教师审核台</button></form><details><summary>首次初始化教师身份</summary><form onSubmit={e => { e.preventDefault(); void submit('/api/teacher/bootstrap', { teacher_id: teacherId, display_name: displayName, password, bootstrap_token: bootstrapToken }) }}><label>显示名称<input value={displayName} onChange={e => setDisplayName(e.target.value)} required /></label><label>初始化凭据<input type="password" value={bootstrapToken} onChange={e => setBootstrapToken(e.target.value)} required /></label><button className="sp-secondary" disabled={loading}>创建教师身份</button></form></details>{error && <div className="sp-alert error" role="alert">{error}</div>}</section></main>
  return <div className="sp-root"><header className="sp-topbar"><a className="sp-brand" href="#/teacher">CommDoctor <small>教师审核台</small></a><div className="sp-profile"><span className="sp-user-name">{teacher.display_name}<small>{teacher.teacher_id} · {teacher.scope_lab_code}</small></span><button className="sp-logout" onClick={() => { void call('/api/teacher/logout', { method: 'POST' }).finally(() => setTeacher(null)) }}>退出</button></div></header><main className="sp-page"><section className="sp-lobby-banner"><div><p className="sp-overline">审核队列 / Stage05 Practice</p><h1>把评分证据，落到可追溯的审核决定。</h1><p>当前范围只包含 Practice 提交。每次状态变化都绑定版本、审核人、时间和意见。</p></div></section>{error && <div className="sp-alert error" role="alert">{error}</div>}<section className="sp-grade-table-wrap"><div className="sp-table-scroll"><table className="sp-grade-table"><thead><tr><th>学生</th><th>提交</th><th>分数</th><th>状态</th><th>操作</th></tr></thead><tbody>{records.map(row => <tr key={row.submission_id}><td><strong>{row.display_name}</strong><small>{row.student_id}</small></td><td><small>{new Date(row.submitted_at).toLocaleString('zh-CN', { hour12: false })}</small></td><td>{row.total_score.toFixed(2)}</td><td>{row.status}</td><td><button className="sp-link-button" onClick={() => call<ReviewDetail>(`/api/teacher/reviews/${row.submission_id}`).then(setDetail)} disabled={loading}>查看证据</button></td></tr>)}</tbody></table></div></section>{detail && <section className="sp-submission-report"><p className="sp-overline">{detail.student_id} · revision {detail.review.revision}</p><h2>提交证据与学生分析</h2><pre>{JSON.stringify(detail.snapshot, null, 2)}</pre><p>当前状态：<strong>{detail.review.status}</strong></p>{detail.review.status === 'WAITING' && <><label>审核意见<textarea value={comment} onChange={e => setComment(e.target.value)} minLength={10} /></label><div className="sp-rail-actions"><button className="sp-primary" disabled={loading || comment.length < 10} onClick={() => void review('APPROVED')}>通过审核</button><button className="sp-secondary" disabled={loading || comment.length < 10} onClick={() => void review('RETURNED')}>退回修改</button></div></>}</section>}</main></div>
}
