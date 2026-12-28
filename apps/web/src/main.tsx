import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'
import LiveSearch from './LiveSearch'

type Method = "bm25" | "semantic" | "hybrid"
const methodLabels:Record<Method,string> = {bm25:"BM25",semantic:"BGE semantic",hybrid:"Hybrid (BM25 + BGE)"}
type Status = {release_id: string; corpus_kind: string; case_count: number; retrieval: string; generation: string; generation_model:string|null; semantic_state:"disabled"|"unavailable"|"ready"; available_methods:Method[]; embedding_model:string|null; live_enabled:boolean}
type Source = {pmcid:string; pmid:string; doi:string; article_title:string; authors:string[]; journal:string; year:number; publisher_url:string; license_url:string; consent_note:string; consent_locator:string; license_locator:string; review_date:string; modification_notice:string; attribution_notice:string}
type Match = {rank:number; id:string; title:string; summary:string; tags:string[]; matched_terms:string[]; evidence_ids:string[]; source?:Source}
type Evidence = {id:string; section:string; text:string; locator?:string}
type Citation = {case_id:string;title:string;evidence_id:string;section:string;text:string;locator:string|null;matched_terms:string[];source:Source|null}
type Comparison = {state:'grounded'|'abstained'|'unavailable';message:string;effective_method:Method|null;model:string|null;citations:Citation[]}
type Detail = {id:string; title:string; summary:string; tags:string[]; evidence:Evidence[]; source?:Source}
const fictionalExamples = [
  'Persistent dry cough, fatigue and patchy peripheral lung opacities',
  'Fever, productive cough and focal lower-lobe opacity',
  'Intermittent wheezing, chest tightness and nighttime cough',
]
const literatureExamples = [
  'Dry cough, persistent exertional dyspnea and ground-glass opacities after fever',
  'Fever, cough, wheezing and rapidly worsening chest tightness',
  'Pleuritic chest pain, dyspnea and pleural effusion after pneumonia',
]
async function api<T>(path:string, init?:RequestInit):Promise<T> {
  const response = await fetch(path, { ...init, cache:'no-store' })
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw Object.assign(new Error(typeof data?.detail === 'string' ? data.detail : 'Local API request failed. Please try again.'), {status:response.status})
  }
  return await response.json() as T
}

function App() {
  const [status,setStatus] = useState<Status|null>(null)
  const [live,setLive] = useState(false)
  const [method,setMethod] = useState<Method>('bm25')
  const [searchInfo,setSearchInfo] = useState<{effective_method:Method;warning:string|null;candidate_count:number}|null>(null)
  const [statusError,setStatusError] = useState(false)
  const [query,setQuery] = useState('')
  const [confirmed,setConfirmed] = useState(false)
  const [loading,setLoading] = useState(false)
  const [comparing,setComparing] = useState(false)
  const [comparison,setComparison] = useState<Comparison|null>(null)
  const [error,setError] = useState('')
  const [results,setResults] = useState<Match[]|null>(null)
  const [selected,setSelected] = useState<string|null>(null)
  const [detail,setDetail] = useState<Detail|null>(null)
  const [detailError,setDetailError] = useState('')
  const detailRequest = useRef<AbortController|null>(null)
  const detailHeading = useRef<HTMLHeadingElement|null>(null)
  const searchRef = useRef<HTMLTextAreaElement|null>(null)
  const [submitted,setSubmitted] = useState('')
  const literature = status?.corpus_kind === 'literature_preview'
  const expanded = status?.release_id === 'literature-preview-v2'
  const examples = literature ? (expanded ? [...literatureExamples,'Repeated lightheadedness with slow sinus rhythm and an atrial mass','Progressive abdominal swelling after blunt trauma','Sudden one-sided hearing loss and vertigo'] : literatureExamples) : fictionalExamples
  const exampleLabels = literature ? (expanded ? ['Persistent dyspnea','Acute fever','Pleuritic pain','Near-fainting','Abdominal swelling','Hearing loss'] : ['Persistent dyspnea','Acute fever','Pleuritic pain']) : ['Persistent cough','Acute fever','Intermittent wheeze']
  useEffect(() => {
    const controller = new AbortController()
    api<Status>('/api/status',{signal:controller.signal}).then(value=>{setStatus(value);setMethod(value.available_methods.includes('hybrid')?'hybrid':'bm25')}).catch(e=>{if(e.name!=='AbortError')setStatusError(true)})
    return ()=>controller.abort()
  },[])
  useEffect(()=>()=>detailRequest.current?.abort(),[])
  async function openCase(id:string) {
    detailRequest.current?.abort()
    const controller = new AbortController()
    detailRequest.current=controller
    setSelected(id);setDetail(null);setDetailError('')
    try {
      const value = await api<{case:Detail}>('/api/cases/'+encodeURIComponent(id),{signal:controller.signal})
      if (!controller.signal.aborted) { setDetail(value.case); requestAnimationFrame(()=>detailHeading.current?.focus({preventScroll:false})) }
    } catch(e) { if(!controller.signal.aborted) setDetailError(e instanceof Error?e.message:'Unable to load evidence.') }
  }
  async function search(event:FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if(loading || comparing || !status) return
    if(!confirmed){setError('Confirm that your description is fictional and contains no identifying information.');return}
    if(query.trim().length<3){setError('Enter a descriptive search query.');return}
    setLoading(true);setComparison(null);setError('');setResults(null);setSearchInfo(null);setSubmitted('');setSelected(null);setDetail(null);detailRequest.current?.abort();setDetailError('')
    try {
      const data=await api<{results:Match[];effective_method:Method;warning:string|null;candidate_count:number}>('/api/search',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query,fictional_only:confirmed,method})})
      setResults(data.results);setSearchInfo(data);setSubmitted(query.trim())
    } catch(e){setError(e instanceof Error?e.message:'Search unavailable. Check the local server.')}
    finally{setLoading(false)}
  }
  async function compare() {
    if(comparing || loading || !submitted || !searchInfo || !status || status.generation!=='ready') return
    setComparing(true);setComparison(null)
    try {
      const value=await api<Comparison>('/api/compare',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:submitted,fictional_only:true,method:searchInfo.effective_method})})
      setComparison(value)
    } catch {
      setComparison({state:'unavailable',message:'Comparison unavailable. The retrieved evidence is still accessible.',effective_method:null,model:null,citations:[]})
    } finally { setComparing(false) }
  }
  function resetResults(){setComparison(null);setResults(null);setSearchInfo(null);setSubmitted('');detailRequest.current?.abort();setSelected(null);setDetail(null);setDetailError('')}
  function editQuery(value:string){setQuery(value);setConfirmed(false);setError('');resetResults()}
  function clearSearch(){editQuery('');searchRef.current?.focus()}
  function useExample(example:string){editQuery(example);searchRef.current?.focus()}

  return <div className="app"><a className="skip-link" href="#main-content">Skip to search workspace</a>
    <header className="topbar">
      <div className="brand"><div className="mark" aria-hidden="true"><i/><i/><i/></div><div><strong>Case<span>Match</span></strong><small>Clinical literature explorer</small></div></div>
      <div className="header-right"><span className={'connection '+(status?'online':'')}><span className="dot"/>{status?'Local API connected':statusError?'API unavailable':'Connecting…'}</span><span className="version">Research preview</span></div>
    </header>
    <main id="main-content">
      <div className="intro"><div><h1>{live?'Published case discovery':'Explore similar cases'}</h1><p>{live?'Search published reports, then screen selected sources for evidence.':'Retrieve case descriptions and inspect their source observations.'}</p></div><div className="mode"><span>{live?'Live sources':literature?'Private corpus':'Fictional corpus'}</span><strong>{live?'Europe PMC + PubMed':<>{status?status.case_count:'—'} {literature?'published reports':'demo cases'}</>}</strong><small>{status?.semantic_state==='ready'?'Local BGE embeddings ready':'Keyword search · BM25'}</small></div></div>
      {status?.live_enabled&&<div className="scope-switch" role="group" aria-label="Search scope"><button type="button" aria-pressed={!live} disabled={loading||comparing} onClick={()=>setLive(false)}>Offline cases</button><button type="button" aria-pressed={live} disabled={loading||comparing} onClick={()=>setLive(true)}>Live literature</button></div>}
      {live&&status?.live_enabled?<LiveSearch availableMethods={status.available_methods} request={api}/>:<>
      <div className="notice"><span className="notice-icon" aria-hidden="true">i</span><div>{literature?<><strong>Private literature preview.</strong> Source-screened published observations, paraphrased and minimized. Independent human review is pending; not approved for public release.</>:<><strong>Fictional demonstration only.</strong> These cases are invented, not published reports or medical evidence.</>} Do not enter real patient information. This is not a diagnostic or treatment tool.</div></div>
      <section className="search-panel" aria-labelledby="search-title">
        <div className="section-head"><div><h2 id="search-title">Case description</h2><p>Describe a hypothetical presentation or choose a sample.</p></div><button className="text-button" type="button" onClick={clearSearch} disabled={loading||comparing}>Clear workspace</button></div>
        <form onSubmit={search}>
          <label className="field-label" htmlFor="query">Search description</label>
          <textarea id="query" ref={searchRef} value={query} maxLength={400} onChange={e=>editQuery(e.target.value)} placeholder="e.g. persistent dry cough, fatigue and patchy peripheral opacities…" rows={3} disabled={loading||comparing} required/>
          <div className="input-meta"><span>Fictional, non-identifying descriptions only</span><span>{query.length}/400</span></div>
          <div className="samples"><span>Try:</span>{examples.map((example,i)=><button key={example} type="button" disabled={loading||comparing} onClick={()=>useExample(example)}>{exampleLabels[i]}</button>)}</div>
          <div className="retrieval-control"><label className="field-label" htmlFor="retrieval-method">Retrieval method</label><select id="retrieval-method" value={method} onChange={e=>{setMethod(e.target.value as Method);resetResults()}} disabled={!status||loading||comparing}>{(Object.keys(methodLabels) as Method[]).map(m=><option key={m} value={m} disabled={!status?.available_methods.includes(m)}>{methodLabels[m]}</option>)}</select><small>{status?.semantic_state==='ready'?'Runs locally on CPU. No external query requests.':status?.semantic_state==='unavailable'?'Semantic model unavailable; keyword search remains active.':'To enable semantic search, start with --semantic after model setup.'}</small></div>
          <div className="search-actions"><label className="consent"><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)} disabled={loading||comparing}/> <span>I confirm this description is fictional and non-identifying.</span></label><button className="primary" type="submit" disabled={loading || comparing || !status || !confirmed || query.trim().length<3}>{loading?'Searching…':'Find similar cases'} <span aria-hidden="true">→</span></button></div>
          {error&&<div className="error" role="alert">{error}</div>}
        </form>
      </section>
      {results!==null&&results.length>0&&<section className="rag-panel" aria-labelledby="rag-title">
        <div className="section-head"><div><h2 id="rag-title">Evidence comparison</h2><p>{status?.generation==='ready'?'Local Qwen · AI selects source observations; citations resolve to canonical evidence.':'Local generation is disabled or unavailable; search and evidence remain accessible.'}</p></div>
          <button type="button" className="primary" onClick={compare} disabled={comparing||loading||status?.generation!=='ready'}>{comparing?'Selecting evidence…':'Generate evidence comparison'} <span aria-hidden="true">→</span></button></div>
        <p className="rag-query">Comparison for: <strong>{submitted}</strong></p>
        <div aria-live="polite">{comparing&&<p className="rag-state">Running the local CPU model. This may take up to 90 seconds.</p>}
        {status?.generation!=='ready'&&<p className="rag-state">Start with <code>--rag</code> after one-time <code>--setup-rag</code>.</p>}
        {comparison&&<><p className={comparison.state==='grounded'?'rag-state':'retrieval-warning'}>{comparison.message}</p>
          {comparison.effective_method&&<p className="rag-meta">Retrieval: {methodLabels[comparison.effective_method]}{comparison.model?' · '+comparison.model:''}</p>}
          {comparison.state==='grounded'&&<div className="rag-citations">{comparison.citations.map((citation,index)=><article key={citation.evidence_id} className="rag-citation">
            <div className="match-meta"><span className="rank">[{index+1}]</span><span>{citation.evidence_id}</span></div>
            <h3>{citation.title}</h3><p>{citation.text}</p>
            <p className="rag-meta">Context-matched features (heuristic): {citation.matched_terms.join(', ')}{citation.locator?' · Source section: '+citation.locator:''}</p>
            <div className="source-links"><button type="button" className="text-button" onClick={()=>openCase(citation.case_id)}>View canonical evidence ↗</button>{citation.source&&<a href={citation.source.publisher_url} target="_blank" rel="noreferrer">Original publication ↗</a>}</div>
          </article>)}</div>}
        </>}</div>
      </section>}
      <div className="workspace">
        <section className="results" aria-labelledby="results-title">
          <div className="workspace-heading"><div><h2 id="results-title">Search results</h2><p>{results===null?'Ranked candidates will appear here.':results.length===0?'No matching terms found in this corpus.':`${results.length}${searchInfo&&searchInfo.candidate_count>results.length?' of '+searchInfo.candidate_count:''} ${searchInfo?.effective_method==='bm25'?'matching':'ranked'} ${literature?'published':'fictional'} ${results.length===1?'case':'cases'}`}</p></div><span className="pill">{methodLabels[searchInfo?.effective_method??method]}</span></div>
          <div aria-live="polite">{searchInfo?.warning&&<p className="retrieval-warning" role="status">{searchInfo.warning}</p>}{loading?<div className="empty">Searching cases…</div>:results===null?<div className="empty"><h3>Start with a description</h3><p>Submit a fictional scenario to retrieve matching cases.</p></div>:results.length===0?<div className="empty"><h3>No matching cases</h3><p>Try a shorter description or one of the examples. No clinical conclusion can be drawn.</p></div>:<><p className="search-context">Results for: <span>{submitted}</span></p>{results.map(match=><article key={match.id} className={'match '+(selected===match.id?'selected':'')}><div className="match-meta"><span className="rank">#{match.rank}</span><span>{match.id}</span><span className={match.source?'published':'fictional'}>{match.source?'Published report':'Fictional'}</span></div><h3>{match.title}</h3><p>{match.summary}</p>{match.source&&<p className="bibliography">{match.source.authors[0]} et al. · {match.source.journal} · {match.source.year}</p>}<div className="tags">{match.tags.map(tag=><span key={tag}>{tag}</span>)}</div><div className="match-footer"><span>{match.matched_terms.length} keyword overlaps · {match.evidence_ids.length} passages</span><button type="button" className="evidence-button" aria-pressed={selected===match.id} onClick={()=>openCase(match.id)}>View evidence <span aria-hidden="true">↗</span></button></div></article>)}</>}</div>
        </section>
        <aside className="detail-panel" aria-labelledby="evidence-title">
          <div className="workspace-heading"><div><h2 id="evidence-title" ref={detailHeading} tabIndex={-1}>Case evidence</h2><p>{literature?'Source-linked paraphrases':'Canonical fixture passages'}</p></div></div>
          {detailError?<div className="error" role="alert">{detailError}<button className="text-button" onClick={()=>selected&&openCase(selected)}>Retry</button></div>:detail?<div className="detail-body"><div className="detail-meta"><span className={detail.source?'published':'fictional'}>{detail.source?'Published report':'Fictional case'}</span><span>{detail.id}</span></div><h3>{detail.title}</h3><p>{detail.summary}</p><div className="evidence-list">{detail.evidence.map(passage=><section key={passage.id} id={passage.id} className="passage"><div><strong>{passage.section}</strong><small>{passage.id}</small></div><p>{passage.text}</p>{passage.locator&&<small className="locator">Source section: {passage.locator}</small>}</section>)}</div>{detail.source?<section className="source-card"><h4>Original publication</h4><p><strong>{detail.source.article_title}</strong></p><p>{detail.source.authors.join(', ')} · {detail.source.journal} ({detail.source.year})</p><div className="source-links"><a href={detail.source.publisher_url} target="_blank" rel="noreferrer">Publisher article ↗</a><a href={'https://pubmed.ncbi.nlm.nih.gov/'+detail.source.pmid+'/'} target="_blank" rel="noreferrer">PubMed ↗</a><a href={'https://pmc.ncbi.nlm.nih.gov/articles/'+detail.source.pmcid+'/'} target="_blank" rel="noreferrer">PMC ↗</a><a href={detail.source.license_url} target="_blank" rel="noreferrer">CC BY 4.0 ↗</a></div><p className="source-note">DOI: {detail.source.doi}</p><p className="source-note">{detail.source.attribution_notice} {detail.source.modification_notice}</p><p className="source-note">Publication consent: {detail.source.consent_note} ({detail.source.consent_locator})</p><p className="source-note">Source-screened {detail.source.review_date}; independent human review pending.</p></section>:<p className="source-note">Source: local fictional fixture release {status?.release_id??'fictional-v1'}. No publication or external citation exists.</p>}</div>:<div className="empty detail-empty"><h3>{selected?'Loading evidence…':'Select a case'}</h3><p>Inspect the source passages connected to a result.</p></div>}
          <div className="limits"><strong>About these results</strong><p>BM25 ranks matching words; BGE ranks embedding similarity; hybrid combines both rankings. Up to eight candidates are shown. Semantic-only search can return unrelated candidates; expanded-corpus hybrid search requires at least one shared keyword. This may omit valid synonym-only matches. Rankings are not clinical probabilities. AI comparison selects bounded source observations only; it cannot establish clinical equivalence or recommend care.</p></div>
        </aside>
      </div>
      </>}
      <footer><span>CaseMatch · Local research prototype</span><span>{live?'Live private preview':literature?'Private literature preview':'Fictional evidence only'} · No submitted queries written to disk</span></footer>
    </main>
  </div>
}
createRoot(document.getElementById('root')!).render(<App/>)
