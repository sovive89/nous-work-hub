'use client';
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { createClient, type Session } from '@supabase/supabase-js';

type Project = { id: string; organization_id: string; name: string };
type Memory = { id: string; created_by: string; scope: 'private' | 'project'; kind: 'fact' | 'decision' | 'preference' | 'procedure'; content: string; source: string; created_at: string };
type Execution = { id: string; prompt: string; status: 'running' | 'completed' | 'failed'; result: string | null; error: string | null; created_at: string };
const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
const auth = url && key ? createClient(url, key) : null;
const api = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
const buttonStyle = 'rounded-lg bg-orange-400 px-4 py-2 font-semibold text-slate-950 disabled:opacity-50';
async function call<T>(path: string, token: string, signal?: AbortSignal, payload?: object, method?: string): Promise<T> {
  const response = await fetch(api + path, { signal, method: method || (payload === undefined ? 'GET' : 'POST'),
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    ...(payload === undefined ? {} : { body: JSON.stringify(payload) }) });
  if (!response.ok) throw new Error(`Solicitação recusada (HTTP ${response.status}).`);
  return response.json() as Promise<T>;
}
function path(p: Project) { return `/v1/organizations/${p.organization_id}/projects/${p.id}/executions`; }
function memoryPath(p: Project) { return `/v1/organizations/${p.organization_id}/projects/${p.id}/memories`; }
export default function Home() {
  const [session, setSession] = useState<Session | null>(null);
  const [ready, setReady] = useState(false);
  const previousUser = useRef<string | undefined>(undefined);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [projects, setProjects] = useState<Project[]>([]);
  const [selected, setSelected] = useState('');
  const [history, setHistory] = useState<Execution[]>([]);
  const [prompt, setPrompt] = useState('');
  const [memories, setMemories] = useState<Memory[]>([]);
  const [memoryContent, setMemoryContent] = useState('');
  const [memoryScope, setMemoryScope] = useState<Memory['scope']>('private');
  const [memoryKind, setMemoryKind] = useState<Memory['kind']>('fact');
  const [useMemory, setUseMemory] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);
  const [expanded, setExpanded] = useState(false);
  const token = session?.access_token;
  const project = projects.find(p => p.id === selected);
  useEffect(() => {
    if (!auth) { setReady(true); return; }
    const {data: {subscription}} = auth.auth.onAuthStateChange((_event, s) => {
      if (previousUser.current !== s?.user.id) {
        previousUser.current = s?.user.id;
        setProjects([]); setSelected(''); setHistory([]); setPrompt(''); setError('');
        setMemories([]); setMemoryContent(''); setMemoryScope('private'); setMemoryKind('fact'); setUseMemory(false);
      }
      setSession(s); setReady(true);
    });
    return () => subscription.unsubscribe();
  }, []);
  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    call<Project[]>('/v1/projects', token, controller.signal).then(items => {
      if (controller.signal.aborted) return;
      setProjects(items); setSelected(previous => items.some(p => p.id === previous) ? previous : items[0]?.id || '');
    }).catch(e => { if (!controller.signal.aborted) setError(String(e.message)); });
    return () => controller.abort();
  }, [token]);
  useEffect(() => {
    setHistory([]); setMemories([]);
    if (!token || !project) return;
    const controller = new AbortController();
    call<Execution[]>(path(project), token, controller.signal).then(items => { if (!controller.signal.aborted) setHistory(items); })
      .catch(e => { if (!controller.signal.aborted) setError(String(e.message)); });
    call<Memory[]>(memoryPath(project), token, controller.signal).then(items => { if (!controller.signal.aborted) setMemories(items); })
      .catch(e => { if (!controller.signal.aborted) setError(String(e.message)); });
    return () => controller.abort();
  }, [token, project, refresh]);
  const login = useCallback(async (e: FormEvent) => {
    e.preventDefault(); if (!auth) return; setBusy(true); setError('');
    try { const {error} = await auth.auth.signInWithPassword({email,password}); if (error) setError('Não foi possível autenticar.'); }
    catch { setError('Serviço de autenticação indisponível.'); }
    finally { setBusy(false); setPassword(''); }
  }, [email,password]);
  async function submit(e: FormEvent) {
    e.preventDefault(); if (!token || !project || !prompt.trim()) return;
    setBusy(true); setError('');
    try { await call<Execution>(path(project), token, undefined, {prompt: prompt.trim(), use_memory: useMemory}); setPrompt(''); }
    catch(e) { setError(e instanceof Error ? e.message : 'Falha na execução.'); }
    finally { setRefresh(r => r+1); setBusy(false); }
  }
  async function saveMemory(e: FormEvent) {
    e.preventDefault(); if (!token || !project || !memoryContent.trim()) return;
    setBusy(true); setError('');
    try { await call<Memory>(memoryPath(project), token, undefined, {content: memoryContent.trim(), scope: memoryScope, kind: memoryKind}); setMemoryContent(''); setMemoryScope('private'); }
    catch(e) { setError(e instanceof Error ? e.message : 'Falha ao salvar memória.'); }
    finally { setRefresh(r=>r+1); setBusy(false); }
  }
  async function removeMemory(id: string) {
    if (!token || !project || !window.confirm('Excluir esta memória?')) return;
    setBusy(true); setError('');
    try { await call<{deleted:boolean}>(memoryPath(project)+'/'+id, token, undefined, undefined, 'DELETE'); }
    catch(e) { setError(e instanceof Error ? e.message : 'Falha ao excluir memória.'); }
    finally { setRefresh(r=>r+1); setBusy(false); }
  }
  return <main className="mx-auto max-w-6xl p-5 md:p-10">
    <header className="mb-8 flex flex-wrap items-center justify-between gap-4">
      <div><div className="text-xs font-medium tracking-[.3em] text-orange-400">NØÜS / WORKSPACE</div><h1 className="mt-2 text-3xl font-semibold">Orquestração de agentes</h1><p className="text-slate-400">Conecte, entenda, evolua.</p></div>
      {session && <button disabled={busy} onClick={async () => { const {error} = await auth!.auth.signOut(); if (error) setError('Falha ao sair.'); }} className="rounded-lg px-4 py-2 ring-1 ring-slate-600">Sair</button>}
    </header>
    {error && <p role="alert" className="mb-4 text-orange-300">{error}</p>}
    {!auth ? <p>Configure as variáveis públicas do Supabase.</p> : !ready ? <p>Carregando sessão...</p> : !session ?
      <form onSubmit={login} className="panel max-w-md space-y-4"><h2 className="text-xl font-semibold">Acesso</h2>
        <label className="block">E-mail<input required type="email" autoComplete="email" value={email} onChange={e=>setEmail(e.target.value)}/></label>
        <label className="block">Senha<input required type="password" autoComplete="current-password" value={password} onChange={e=>setPassword(e.target.value)}/></label>
        <button className={buttonStyle} disabled={busy}>Entrar</button>
      </form> : <>
      <section className="panel mb-4"><label className="block">Projeto<select disabled={busy || !projects.length} value={selected} onChange={e=>{setSelected(e.target.value); setHistory([]); setMemories([]); setPrompt(''); setMemoryContent(''); setMemoryScope('private'); setMemoryKind('fact'); setUseMemory(false);}}><option value="">Selecione</option>{projects.map(p=><option key={p.id} value={p.id}>{p.name} · {p.organization_id.slice(0,8)}</option>)}</select></label>
        {!projects.length && <p className="mt-2 text-sm text-slate-400">Nenhum projeto autorizado. Solicite acesso ao administrador.</p>}</section>
      <div className={`grid gap-4 ${expanded ? '' : 'lg:grid-cols-2'}`}>
        <form className="panel space-y-4" onSubmit={submit}><h2 className="text-xl font-semibold">Nova solicitação</h2>
          <label className="block">Instruções<textarea rows={7} required maxLength={12000} value={prompt} onChange={e=>setPrompt(e.target.value)} placeholder="O que o agente deve fazer?" disabled={busy}/></label>
          <label className="flex items-center gap-2 text-sm"><input className="!w-auto" type="checkbox" checked={useMemory} disabled={busy || !project} onChange={e=>setUseMemory(e.target.checked)}/> Usar memórias compartilhadas neste pedido (podem ser enviadas ao provedor de IA).</label>
          <button disabled={busy || !project || !prompt.trim()} className={buttonStyle}>{busy ? 'Executando...' : 'Executar agente'}</button>
        </form>
        <section className="panel space-y-4"><div className="flex items-center justify-between gap-2"><h2 className="text-xl font-semibold">Histórico</h2><div className="flex gap-3 text-sm"><button onClick={()=>setRefresh(r=>r+1)}>Atualizar</button><button onClick={()=>setExpanded(x=>!x)}>{expanded ? 'Reduzir' : 'Expandir'}</button></div></div>
          {!history.length && <p className="text-slate-400">Nenhuma execução neste projeto.</p>}
          {history.map(item=><article key={item.id} className="space-y-2 rounded-lg bg-slate-950/60 p-4"><div className="flex flex-wrap justify-between gap-2 text-xs text-slate-400"><span>{item.status}</span><time>{new Date(item.created_at).toLocaleString('pt-BR')}</time></div><p className="break-words font-semibold">{item.prompt}</p><p className="whitespace-pre-wrap break-words">{item.result || item.error || 'Em processamento'}</p></article>)}
        </section>
      </div>
      {project && <section className="panel mt-4 space-y-4"><h2 className="text-xl font-semibold">Memory Mesh</h2>
        <p className="text-sm text-slate-400">Privada: apenas você. Compartilhada: todos os membros deste projeto. O histórico de agentes é compartilhado; memórias privadas nunca entram nele automaticamente.</p>
        <form onSubmit={saveMemory} className="space-y-3">
          <label className="block">Memória<textarea rows={3} required maxLength={4000} disabled={busy} value={memoryContent} onChange={e=>setMemoryContent(e.target.value)} placeholder="Fato, decisão ou procedimento..."/></label>
          <div className="grid gap-2 sm:grid-cols-2"><label>Visibilidade<select value={memoryScope} disabled={busy} onChange={e=>setMemoryScope(e.target.value as Memory['scope'])}><option value="private">Privada</option><option value="project">Compartilhada no projeto</option></select></label>
          <label>Tipo<select value={memoryKind} disabled={busy} onChange={e=>setMemoryKind(e.target.value as Memory['kind'])}><option value="fact">Fato</option><option value="decision">Decisão</option><option value="preference">Preferência</option><option value="procedure">Procedimento</option></select></label></div>
          <button className={buttonStyle} disabled={busy || !memoryContent.trim()}>Salvar memória</button>
        </form>
        {!memories.length && <p className="text-sm text-slate-400">Nenhuma memória registrada.</p>}
        {memories.map(m=><article key={m.id} className="rounded-lg bg-slate-950/60 p-3"><div className="flex justify-between gap-2 text-xs text-slate-400"><span>{m.scope === 'private' ? 'Privada' : 'Projeto'} · {m.kind} · {m.source} · {new Date(m.created_at).toLocaleString('pt-BR')}</span>{m.created_by === session.user.id && <button disabled={busy} onClick={()=>removeMemory(m.id)}>Excluir</button>}</div><p className="mt-2 whitespace-pre-wrap break-words">{m.content}</p></article>)}
      </section>}
    </>}
  </main>;
}
