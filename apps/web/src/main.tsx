import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'
import FeatureReview from './FeatureReview'
import LiveSearch from './LiveSearch'
import {EvidenceMap, focusPassage} from './EvidenceMap'
import type {Alignment} from './EvidenceMap'
import PrivateCollection from './PrivateCollection'
import type {Collection} from './PrivateCollection'

type Method = "bm25" | "semantic" | "hybrid"
const methodLabels:Record<Method,string> = {bm25:"BM25",semantic:"BGE semantic",hybrid:"Hybrid (BM25 + BGE)"}
type Status = {public_demo?:boolean; collection?:Collection|null; release_id: string; corpus_kind: string; case_count: number; retrieval: string; generation: string; generation_model:string|null; semantic_state:"disabled"|"unavailable"|"ready"; available_methods:Method[]; embedding_model:string|null; live_enabled:boolean}
type Source = {pmcid:string; pmid:string; doi:string; article_title:string; authors:string[]; journal:string; year:number; publisher_url:string; license_url:string; consent_note:string; consent_locator:string; license_locator:string; review_date:string; modification_notice:string; attribution_notice:string}
type Conflict = {concept:string; requested:'present'|'absent'; observed:'present'|'absent'; evidence_ids:string[]}
type Match = {alignment:Alignment[]; rank:number; conflicts:Conflict[]; id:string; title:string; summary:string; tags:string[]; matched_terms:string[]; evidence_ids:string[]; source?:Source}
type Evidence = {id:string; section:string; text:string; locator?:string}
type Citation = {case_id:string;title:string;evidence_id:string;section:string;text:string;locator:string|null;matched_terms:string[];source:Source|null}
type Comparison = {selector?:'rules'|'qwen'|'hosted'|'none';hosted_state?:'completed'|'fallback'|'not_needed';cached?:boolean;state:'grounded'|'abstained'|'unavailable';message:string;effective_method:Method|null;model:string|null;citations:Citation[]}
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
    throw Object.assign(new Error(typeof data?.detail === 'string' ? data.detail : 'API request failed. Please try again.'), {status:response.status})
  }
  return await response.json() as T
}

function ConflictNotice({items}:{items:Conflict[]}) {
  if (!items.length) return null
  return <div className="finding-difference">
    <strong>Possible conflict</strong>
    {items.map(item=><p key={item.concept}>
      <b>{item.concept}</b> appears {item.requested} in your description and {item.observed} in {item.evidence_ids.join(', ')}.
    </p>)}
    <small>Automated check. This case is excluded from passage selection.</small>
  </div>
}

type Api = typeof api

function App({request,initialStatus,onEnd}:{request:Api;initialStatus:Status;onEnd?:()=>Promise<void>}) {
  const api = request
  const [status,setStatus] = useState<Status|null>(initialStatus)
  const [live,setLive] = useState(false)
  const publicDemo = initialStatus.public_demo === true
  const hostedConfigured = publicDemo && status?.generation === 'configured'
  const [mutating,setMutating] = useState(false)
  const [ending,setEnding] = useState(false)
  const [confirmEnd,setConfirmEnd] = useState(false)
  const [method,setMethod] = useState<Method>(initialStatus.available_methods.includes('hybrid')?'hybrid':'bm25')
  const [searchInfo,setSearchInfo] = useState<{effective_method:Method;warning:string|null;candidate_count:number}|null>(null)
  const [query,setQuery] = useState('')
  const [confirmed,setConfirmed] = useState(false)
  const [loading,setLoading] = useState(false)
  const [comparing,setComparing] = useState(false)
  const [comparison,setComparison] = useState<Comparison|null>(null)
  const [error,setError] = useState('')
  const [results,setResults] = useState<Match[]|null>(null)
  const [activeReport,setActiveReport] = useState<string|null>(null)
  const report = results?.find(r=>r.id===activeReport) ?? results?.[0]
  const mapHeading = useRef<HTMLHeadingElement>(null)
  const [selected,setSelected] = useState<string|null>(null)
  const [detail,setDetail] = useState<Detail|null>(null)
  const [detailError,setDetailError] = useState('')
  const detailRequest = useRef<AbortController|null>(null)
  const detailHeading = useRef<HTMLHeadingElement|null>(null)
  const searchRef = useRef<HTMLTextAreaElement|null>(null)
  const [submitted,setSubmitted] = useState('')
  const conflicts = results?.find(row=>row.id===detail?.id)?.conflicts ?? []
  const literature = status?.corpus_kind === 'literature_preview'
  const privateMode = status?.corpus_kind === 'private_workspace'
  const collection = status?.collection
  const working = loading||comparing||mutating||ending
  const revision = collection ? {revision:collection.revision} : {}
  const queryDisabled = working || (privateMode && !collection?.reports.length)
  const expanded = status?.release_id === 'literature-preview-v2'
  const examples = literature ? (expanded ? [...literatureExamples,'Repeated lightheadedness with slow sinus rhythm and an atrial mass','Progressive abdominal swelling after blunt trauma','Sudden one-sided hearing loss and vertigo'] : literatureExamples) : publicDemo ? [...fictionalExamples,'Sudden breathlessness and sharp chest pain. No cough.','Abdominal distension and vomiting'] : fictionalExamples
  const exampleLabels = literature ? (expanded ? ['Persistent dyspnea','Acute fever','Pleuritic pain','Near-fainting','Abdominal swelling','Hearing loss'] : ['Persistent dyspnea','Acute fever','Pleuritic pain']) : publicDemo ? ['Persistent cough','Acute fever','Intermittent wheeze','Negated cough','Unsupported example'] : ['Persistent cough','Acute fever','Intermittent wheeze']
  useEffect(()=>()=>detailRequest.current?.abort(),[])
  const pendingPassage = useRef<string | undefined>(undefined)
  useEffect(()=>{
    if(!detail) return
    const id = pendingPassage.current
    if(id && detail.evidence.some(p=>p.id===id)) focusPassage(id)
    else detailHeading.current?.focus()
  },[detail])
  function chooseReport(id:string) {
    setActiveReport(id)
    if(id!==selected) {
      detailRequest.current?.abort()
      setSelected(null);setDetail(null);setDetailError('')
    }
  }
  async function openCase(id:string, passageId?:string) {
    if (results?.some(r=>r.id===id)) setActiveReport(id)
    detailRequest.current?.abort()
    const controller = new AbortController()
    detailRequest.current=controller
    setSelected(id);setDetail(null);setDetailError('')
    try {
      const value = await api<{case:Detail}>('/api/cases/'+encodeURIComponent(id)+(collection?'?revision='+encodeURIComponent(collection.revision):''),{signal:controller.signal})
      if (!controller.signal.aborted) {
        pendingPassage.current=passageId
        setDetail(value.case)
      }
    } catch(e) { if(!controller.signal.aborted) setDetailError(e instanceof Error?e.message:'Unable to load evidence.') }
  }
  async function search(event:FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if(queryDisabled || !status) return
    if(!confirmed){setError('Confirm that your description is fictional and contains no identifying information.');return}
    if(query.trim().length<3){setError('Enter a descriptive search query.');return}
    setLoading(true);setComparison(null);setError('');setResults(null);setActiveReport(null);setSearchInfo(null);setSubmitted('');setSelected(null);setDetail(null);detailRequest.current?.abort();setDetailError('')
    try {
      const data=await api<{results:Match[];effective_method:Method;warning:string|null;candidate_count:number}>('/api/search',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query,fictional_only:confirmed,method,...revision})})
      setResults(data.results);setSearchInfo(data);setSubmitted(query.trim())
    } catch(e){setError(e instanceof Error?e.message:'Search unavailable. Check the local server.')}
    finally{setLoading(false)}
  }
  async function compare(selector:"rules"|"qwen"|"hosted") {
    if(working || !submitted || !searchInfo || (selector==='qwen' && (publicDemo || status?.generation!=='ready')) || (selector==='hosted' && !hostedConfigured)) return
    setComparing(true);setComparison(null)
    try {
      const value=await api<Comparison>('/api/compare',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({selector,query:submitted,fictional_only:true,method:searchInfo.effective_method,...(selector==='hosted'?{remote_ok:true}:{}),...revision})})
      setComparison(value)
    } catch(e) {
      if(privateMode && (e as {status?:number})?.status===409) {resetResults();setError('Collection changed. Refresh the collection and search again.');return}
      setComparison({state:'unavailable',message:'Comparison unavailable. The retrieved evidence is still accessible.',effective_method:null,model:null,citations:[]})
    } finally { setComparing(false) }
  }
  function resetResults(){setComparison(null);setResults(null);setActiveReport(null);setSearchInfo(null);setSubmitted('');detailRequest.current?.abort();setSelected(null);setDetail(null);setDetailError('')}
  function editQuery(value:string){setQuery(value);setConfirmed(false);setError('');resetResults()}
  function updateCollection(value:Collection) {
    setStatus(prev=>prev?{...prev,collection:value,case_count:value.reports.length}:prev)
    setQuery('');setConfirmed(false);resetResults()
  }
  async function refreshCollection() {
    const fresh=await api<Status>('/api/status')
    if(fresh.collection) updateCollection(fresh.collection)
  }
  function collectionBusy(busy:boolean) {
    setMutating(busy)
    if(busy) {resetResults();setError('')}
  }
  function clearSearch(){editQuery('');searchRef.current?.focus()}
  function useExample(example:string){editQuery(example);searchRef.current?.focus()}

  return <div className="app"><a className="skip-link" href="#main-content">Skip to search workspace</a>
    <header className="topbar">
      <div className="brand"><div className="mark" aria-hidden="true"><i/><i/><i/></div><div><strong>Case<span>Match</span></strong><small>Clinical literature explorer</small></div></div>
      <div className="header-right"><span className={'connection '+(status?'online':'')}><span className="dot"/>{status?(publicDemo?'Hosted API connected':'Local API connected'):'Connecting…'}</span><span className="version">{publicDemo?'Public research demo':privateMode?'Private session':'Research preview'}</span>{privateMode&&onEnd&&<button type="button" className="text-button danger-text" disabled={working} onClick={()=>setConfirmEnd(true)}>End session</button>}</div>
    </header>
    <main id="main-content">
      <div className="intro"><div><h1>{privateMode?'Private case workspace':live?'Published case discovery':'Explore similar cases'}</h1><p>{privateMode?'Import your fictional reports, search locally and compare source passages.':live?(publicDemo?'Discover published reports from Europe PMC. Open original publications on PubMed.':'Search published reports, then screen selected sources for evidence.'):'Retrieve case descriptions and inspect their source observations.'}</p></div><div className="mode"><span>{privateMode?'Session collection':live?'Live sources':literature?'Private corpus':'Fictional corpus'}</span><strong>{live?(publicDemo?'Europe PMC':'Europe PMC + PubMed'):<>{status?status.case_count:'—'} {privateMode?'imported reports':literature?'published reports':'demo cases'}</>}</strong><small>{status?.semantic_state==='ready'?(publicDemo?'Hosted BGE embeddings ready':'Local BGE embeddings ready'):'Keyword search · BM25'}</small></div></div>
      {status?.live_enabled&&<div className="scope-switch" role="group" aria-label="Search scope"><button type="button" aria-pressed={!live} disabled={working} onClick={()=>setLive(false)}>{publicDemo?'Fictional case comparison':'Offline cases'}</button><button type="button" aria-pressed={live} disabled={working} onClick={()=>setLive(true)}>Live literature</button></div>}
      {live&&status?.live_enabled?<LiveSearch availableMethods={status.available_methods} request={api} publicDemo={publicDemo}/>:<>
      <div className="notice"><span className="notice-icon" aria-hidden="true">i</span><div>{privateMode?<><strong>Fictional private workspace.</strong> Access is limited to the current local browser session. Reports are cleared on session expiry or end; no persistent storage or hospital identity system. Automated context checks can be wrong. Always inspect the imported passages.</>:literature?<><strong>Private literature preview.</strong> Source-screened published observations, paraphrased and minimized. Independent human review is pending; not approved for public release.</>:<><strong>Fictional demonstration only.</strong> These cases are invented, not published reports or medical evidence.</>} Do not enter real patient information. This is not a diagnostic or treatment tool.</div></div>
      {privateMode&&confirmEnd&&<div className="notice" role="alert"><div><strong>End this session and clear all imported reports?</strong><p>Original files remain unchanged. You will need the terminal access code again.</p><div className="case-actions"><button type="button" className="evidence-button danger-text" disabled={working} onClick={async()=>{setEnding(true);try{await onEnd?.()}catch{setError('Could not end the server session. Stop the terminal process to discard it.')}finally{setEnding(false);setConfirmEnd(false)}}}>End and clear</button><button type="button" className="text-button" disabled={working} onClick={()=>setConfirmEnd(false)}>Cancel</button></div></div></div>}
      {privateMode&&collection&&<PrivateCollection collection={collection} request={api} disabled={working} onBusy={collectionBusy} onCollection={updateCollection} onRefresh={refreshCollection} onView={id=>openCase(id)}/>}
      <section className="search-panel" aria-labelledby="search-title">
        <div className="section-head"><div><h2 id="search-title">Case description</h2><p>{publicDemo?'Choose a supplied fictional case; personal input is not accepted.':privateMode?'Describe a fictional case and search your imported reports.':'Describe a hypothetical presentation or choose a sample.'}</p></div><button className="text-button" type="button" onClick={clearSearch} disabled={working}>Clear search</button></div>
        <form onSubmit={search}>
          <label className="field-label" htmlFor="query">Search description</label>
          <textarea id="query" spellCheck={false} autoComplete="off" ref={searchRef} value={query} maxLength={400} onChange={e=>editQuery(e.target.value)} readOnly={publicDemo} placeholder={publicDemo?"Choose a sample below":"e.g. persistent dry cough, fatigue and patchy peripheral opacities…"} rows={3} disabled={working} required/>
          <div className="input-meta"><span>{publicDemo?"Supplied examples only":"Fictional, non-identifying descriptions only"}</span><span>{query.length}/400</span></div>
          <div className="samples"><span>Try:</span>{examples.map((example,i)=><button key={example} type="button" disabled={working} onClick={()=>useExample(example)}>{exampleLabels[i]}</button>)}</div>
          <div className="retrieval-control"><label className="field-label" htmlFor="retrieval-method">Retrieval method</label><select id="retrieval-method" value={method} onChange={e=>{setMethod(e.target.value as Method);resetResults()}} disabled={!status||working}>{(Object.keys(methodLabels) as Method[]).map(m=><option key={m} value={m} disabled={!status?.available_methods.includes(m)}>{methodLabels[m]}</option>)}</select><small>{status?.semantic_state==='ready'?(publicDemo?'BGE runs on the hosted CPU. No clinical data or arbitrary queries accepted.':'Runs locally on CPU. No external query requests.'):status?.semantic_state==='unavailable'?'Semantic model unavailable; keyword search remains active.':publicDemo?'Keyword search is available.':'To enable semantic search, start with --semantic after model setup.'}</small></div>
          <div className="search-actions"><label className="consent"><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)} disabled={working}/> <span>I confirm this description is fictional and non-identifying.</span></label><button className="primary" type="submit" disabled={queryDisabled || !status || !confirmed || query.trim().length<3}>{loading?'Searching…':'Find similar cases'} <span aria-hidden="true">→</span></button></div>
          {error&&<div className="error" role="alert">{error}</div>}
        </form>
        {confirmed && status && query.trim().length>=3 &&
          <FeatureReview key={query} query={query.trim()} request={api} publicDemo={publicDemo}/>}
      </section>
      {report && results && <section className="rag-panel" aria-labelledby="map-title">
        <div className="section-head">
          <div><h2 id="map-title" ref={mapHeading} tabIndex={-1}>Compare findings</h2>
            <p>Choose a report and follow the passage links to check the wording.</p></div>
          <select className="report-picker" aria-label="Report to compare" value={report.id}
            onChange={e=>chooseReport(e.target.value)}>
            {results.map(r=><option key={r.id} value={r.id}>#{r.rank} · {r.title}</option>)}
          </select>
        </div>
        <div className="report-line"><strong>{report.id}</strong> <span>{report.title}</span></div>
        <EvidenceMap rows={report.alignment} onOpen={id=>openCase(report.id,id)}/>
        <div className="section-head selector-head"><div><h3>Key passages across reports</h3>
          <p>Show passages that cover the most findings with minimal repetition.{!publicDemo && status?.generation==='ready' && ' Qwen can also select from the same eligible passages.'}</p></div>
          <div className="case-actions">
            {hostedConfigured&&<button type="button" className="primary" onClick={()=>compare('hosted')} disabled={working}>Compare with hosted AI</button>}
            <button type="button" className={hostedConfigured?"evidence-button":"primary"} onClick={()=>compare('rules')} disabled={working}>Show key passages</button>
            {!publicDemo&&status?.generation==='ready'&&<button type="button" className="evidence-button" onClick={()=>compare('qwen')} disabled={working}>Select with Qwen</button>}
          </div></div>
        <div aria-live="polite">{comparing&&<p className="rag-state">Selecting source passages…</p>}
        {hostedConfigured&&<p className="rag-meta">Hosted AI: {status?.generation_model}. Clicking the AI button agrees to send only the selected fictional scenario and eligible invented passages to Cloudflare Workers AI. Citations are validated locally on the hosted server; rules are used if inference is unavailable.</p>}
        {!hostedConfigured&&status?.generation!=='ready'&&<p className="rag-meta">{publicDemo?'Rule-based, citation-linked source selection. Hosted AI is not configured.':privateMode?'Rule-based source selection. Qwen is intentionally disabled.':'Qwen is unavailable. Rule-based selection is ready.'}</p>}
        {comparison&&<><p className={comparison.state==='grounded'?'rag-state':'retrieval-warning'}>{comparison.message}</p>
          {comparison.effective_method&&<p className="rag-meta">Retrieval: {methodLabels[comparison.effective_method]}{comparison.model?' · '+comparison.model:''}{comparison.cached?' · Cached comparison':''}</p>}
          {comparison.state==='grounded'&&<div className="rag-citations">{comparison.citations.map((citation,index)=><article key={citation.evidence_id} className="rag-citation">
            <div className="match-meta"><span className="rank">[{index+1}]</span><span>{citation.evidence_id}</span></div>
            <h3>{citation.title}</h3><p>{citation.text}</p>
            <p className="rag-meta">Context-matched features (heuristic): {citation.matched_terms.join(', ')}{citation.locator?' · Source section: '+citation.locator:''}</p>
            <div className="source-links"><button type="button" className="text-button" onClick={()=>openCase(citation.case_id,citation.evidence_id)}>View source passage ↗</button>{citation.source&&<a href={citation.source.publisher_url} target="_blank" rel="noreferrer">Original publication ↗</a>}</div>
          </article>)}</div>}
        </>}</div>
      </section>}
      <div className="workspace">
        <section className="results" aria-labelledby="results-title">
          <div className="workspace-heading"><div><h2 id="results-title">Search results</h2><p>{results===null?'Ranked candidates will appear here.':results.length===0?'No supported matches found in this corpus.':`${results.length}${searchInfo&&searchInfo.candidate_count>results.length?' of '+searchInfo.candidate_count:''} ${searchInfo?.effective_method==='bm25'?'matching':'ranked'} ${privateMode?'imported':literature?'published':'fictional'} ${results.length===1?'case':'cases'}`}</p></div><span className="pill">{methodLabels[searchInfo?.effective_method??method]}</span></div>
          <div aria-live="polite">{searchInfo?.warning&&<p className="retrieval-warning" role="status">{searchInfo.warning}</p>}{loading?<div className="empty">Searching cases…</div>:results===null?<div className="empty"><h3>Start with a description</h3><p>Submit a fictional scenario to retrieve matching cases.</p></div>:results.length===0?<div className="empty"><h3>No matching cases</h3><p>{privateMode?'No supported recognized findings were found. Review imported reports directly or try a different fictional description.':'Try a shorter description or one of the examples.'} No clinical conclusion can be drawn.</p></div>:<><p className="search-context">Results for: <span>{submitted}</span></p>{results.map(match=><article key={match.id} className={'match '+(selected===match.id?'selected':'')}><div className="match-meta"><span className="rank">#{match.rank}</span><span>{match.id}</span><span className={match.source?'published':'fictional'}>{privateMode?'Imported report':match.source?'Published report':'Fictional'}</span></div><h3>{match.title}</h3><p>{match.summary}</p>{match.source&&<p className="bibliography">{match.source.authors[0]} et al. · {match.source.journal} · {match.source.year}</p>}<ConflictNotice items={match.conflicts}/><div className="tags">{match.tags.map(tag=><span key={tag}>{tag}</span>)}</div><div className="match-footer"><span>{match.matched_terms.length} keyword overlaps · {match.evidence_ids.length} {match.evidence_ids.length===1?'passage':'passages'}</span><div className="case-actions"><button type="button" className="text-button" onClick={()=>{chooseReport(match.id);mapHeading.current?.focus()}}>Compare findings</button><button type="button" className="evidence-button" aria-pressed={selected===match.id} onClick={()=>openCase(match.id)}>View evidence <span aria-hidden="true">↗</span></button></div></div></article>)}</>}</div>
        </section>
        <aside className="detail-panel" aria-labelledby="evidence-title">
          <div className="workspace-heading"><div><h2 id="evidence-title" ref={detailHeading} tabIndex={-1}>Case evidence</h2><p>{privateMode?'Exact imported text spans':literature?'Source-linked paraphrases':'Canonical fixture passages'}</p></div></div>
          {detailError?<div className="error" role="alert">{detailError}<button className="text-button" onClick={()=>selected&&openCase(selected)}>Retry</button></div>:detail?<div className="detail-body"><div className="detail-meta"><span className={detail.source?'published':'fictional'}>{privateMode?'Imported report':detail.source?'Published report':'Fictional case'}</span><span>{detail.id}</span></div><h3>{detail.title}</h3><p>{detail.summary}</p><div className="evidence-list">{detail.evidence.map(passage=><section tabIndex={-1} key={passage.id} id={passage.id} className="passage">
            {conflicts.some(c=>c.evidence_ids.includes(passage.id)) && <span className="opposing-passage">Possible conflict · {conflicts.filter(c=>c.evidence_ids.includes(passage.id)).map(c=>c.concept).join(', ')}</span>}<div><strong>{passage.section}</strong><small>{passage.id}</small></div><p>{passage.text}</p>{passage.locator&&<small className="locator">Source section: {passage.locator}</small>}</section>)}</div>{detail.source?<section className="source-card"><h4>Original publication</h4><p><strong>{detail.source.article_title}</strong></p><p>{detail.source.authors.join(', ')} · {detail.source.journal} ({detail.source.year})</p><div className="source-links"><a href={detail.source.publisher_url} target="_blank" rel="noreferrer">Publisher article ↗</a><a href={'https://pubmed.ncbi.nlm.nih.gov/'+detail.source.pmid+'/'} target="_blank" rel="noreferrer">PubMed ↗</a><a href={'https://pmc.ncbi.nlm.nih.gov/articles/'+detail.source.pmcid+'/'} target="_blank" rel="noreferrer">PMC ↗</a><a href={detail.source.license_url} target="_blank" rel="noreferrer">CC BY 4.0 ↗</a></div><p className="source-note">DOI: {detail.source.doi}</p><p className="source-note">{detail.source.attribution_notice} {detail.source.modification_notice}</p><p className="source-note">Publication consent: {detail.source.consent_note} ({detail.source.consent_locator})</p><p className="source-note">Source-screened {detail.source.review_date}; independent human review pending.</p></section>:<p className="source-note">{privateMode?'Source: your imported fictional file. Passage locations refer to decoded report text.':'Source: local fictional fixture release '+(status?.release_id??'fictional-v1')+'. No publication or external citation exists.'}</p>}</div>:<div className="empty detail-empty"><h3>{selected?'Loading evidence…':'Select a case'}</h3><p>Inspect the source passages connected to a result.</p></div>}
          <div className="limits"><strong>About these results</strong><p>Hybrid combines word and embedding rankings. It can move a case with explicit agreement above a conflicting case. The check covers selected symptoms and can miss differences. Missing details are unknown. Up to eight candidates are shown. {privateMode?'Private search withholds candidates without compatible recognized findings or with detected polarity/side conflicts. It can miss valid matches. ':'Semantic-only search can return unrelated candidates. Expanded-corpus hybrid search requires at least one shared keyword; valid synonym-only matches may be omitted. '} Rankings are not clinical probabilities. {publicDemo?"The demo selects bounded fictional source observations only.":"AI comparison selects bounded source observations only; it cannot establish clinical equivalence or recommend care."}</p></div>
        </aside>
      </div>
      </>}
      <footer>{publicDemo?<><span>CaseMatch · Public portfolio demonstration</span><span><a href="https://github.com/likith4sai/casematch" target="_blank" rel="noreferrer">Source &amp; local workspace ↗</a> · No public imports</span></>:<><span>CaseMatch · Local research prototype</span><span>{privateMode?'In-memory private session':live?'Live private preview':literature?'Private literature preview':'Fictional evidence only'} · No submitted queries written to disk</span></>}</footer>
    </main>
  </div>
}
function Gate() {
  const [status,setStatus]=useState<Status|null>(null)
  const [locked,setLocked]=useState(false)
  const [code,setCode]=useState('')
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(false)
  const token=useRef<string|null>(null)
  const [session,setSession]=useState(0)
  function lock(message:string) {
    token.current=null
    setStatus(null);setLocked(true);setCode('');setError(message)
  }
  async function start() {
    setError('');setBusy(true)
    try {setStatus(await api<Status>('/api/status'));setLocked(false)}
    catch(e) {
      if((e as {status?:number}).status===401) lock('')
      else setError('API unavailable. Retry shortly. For a local installation, ensure the server is running.')
    } finally {setBusy(false)}
  }
  useEffect(()=>{void start()},[])
  async function privateRequest<T>(path:string,init?:RequestInit):Promise<T> {
    const credential=token.current
    if(!credential) throw new Error('Private session locked.')
    const headers=new Headers(init?.headers)
    headers.set('Authorization','Bearer '+credential)
    try {
      const result=await api<T>(path,{...init,headers})
      if(credential!==token.current) throw new Error('Private session replaced.')
      return result
    }catch(e){
      if(credential===token.current && (e as {status?:number}).status===401) lock('Session expired or replaced. Unlock again.')
      throw e
    }
  }
  async function unlock(event:FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if(busy) return
    setBusy(true);setError('')
    try{
      const grant=await api<{token:string}>('/api/private/unlock',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code:code.trim()})})
      token.current=grant.token
      setCode('')
      const state=await privateRequest<Status>('/api/status')
      setSession(x=>x+1);setStatus(state);setLocked(false)
    }catch(e){
      token.current=null
      setError(e instanceof Error?e.message:'Could not unlock the workspace.')
    }finally{setBusy(false)}
  }
  useEffect(()=>{
    if(status?.corpus_kind!=='private_workspace')return
    // Check access without extending server inactivity. The page never saves
    // credentials or reports in local/session storage. Background timers may be throttled.
    const check=async()=>{
      const checking=token.current
      if(!checking)return
      try{await privateRequest('/api/private/check')}
      catch(e){if(token.current===checking)lock('Connection lost. Unlock again when the local server is available.')}
    }
    const timer=window.setInterval(check,30000)
    const onVisible=()=>{if(document.visibilityState==='visible')void check()}
    const onPageShow=(e:PageTransitionEvent)=>{if(e.persisted)lock('Unlock the restored page again.')}
    window.addEventListener('focus',check)
    window.addEventListener('pageshow',onPageShow)
    document.addEventListener('visibilitychange',onVisible)
    return ()=>{clearInterval(timer);window.removeEventListener('focus',check);window.removeEventListener('pageshow',onPageShow);document.removeEventListener('visibilitychange',onVisible)}
  },[status?.corpus_kind,session])
  if(status) return <App key={session} initialStatus={status} request={status.corpus_kind==='private_workspace'?privateRequest:api} onEnd={status.corpus_kind==='private_workspace'?async()=>{await privateRequest('/api/private/end',{method:'POST'});lock('Session ended and imported reports cleared.')}:undefined}/>
  return <div className="app"><header className="topbar"><div className="brand"><div className="mark" aria-hidden="true"><i/><i/><i/></div><div><strong>Case<span>Match</span></strong><small>Clinical literature explorer</small></div></div></header>
    <main className="unlock-main"><section className="search-panel unlock-panel">
      <h1>{locked?'Unlock private workspace':'Connect to CaseMatch'}</h1>
      {locked?<><p>Enter the access code displayed in the terminal that started CaseMatch. Keep it private.</p>
      <form onSubmit={unlock}><label htmlFor="access-code" className="field-label">Local access code</label>
        <input id="access-code" className="access-input" type="password" required autoComplete="off" spellCheck={false} maxLength={100} value={code} onChange={e=>setCode(e.target.value)} disabled={busy}/>
        <div className="case-actions"><button type="submit" className="primary" disabled={busy||!code.trim()}>{busy?'Unlocking…':'Unlock workspace'}</button></div>
      </form><p className="source-note">One active access token. Reloading requires the terminal code again. Server sessions clear after 15 minutes of inactivity or 8 hours total. Fictional data only.</p></>:<><p>{busy?'Connecting to CaseMatch…':'Try connecting again.'}</p><button className="primary" disabled={busy} onClick={start}>Retry</button></>}
      {error&&<p className="error" role="alert">{error}</p>}
    </section></main></div>
}
createRoot(document.getElementById('root')!).render(<Gate/>)
