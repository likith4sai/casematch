import {useEffect, useRef, useState} from 'react'
import {EvidenceMap, focusPassage} from './EvidenceMap'
import type {Alignment} from './EvidenceMap'
import type {FormEvent} from 'react'

type Method = 'bm25'|'semantic'|'hybrid'
type Provider = 'europe_pmc'|'pubmed'
const providers:Record<Provider,string> = {europe_pmc:'Europe PMC',pubmed:'PubMed'}
const methods:Record<Method,string> = {bm25:'BM25',semantic:'BGE semantic',hybrid:'Hybrid (BM25 + BGE)'}
type ProviderStatus = {provider:Provider;state:string;total_hits:number|null;returned:number;accepted:number}
type Article = {rank:number;pmid:string;pmcid:string|null;doi:string|null;title:string;authors:string;journal:string;year:string;providers:Provider[];provider_ranks:Partial<Record<Provider,number>>;oa_reported:boolean|null;source_url:string;matched_terms:string[];evidence_available:false}
type LiveResponse = {cached?:boolean;search_id?:string;state:'ok'|'partial'|'unavailable';provider_status:ProviderStatus[];candidate_count:number;ranked_count:number;conflicting_pmids:number;status_notice_pmids:number;requested_method:Method;effective_method:Method;warning:string|null;results:Article[]}
type EvidenceSource = {pmcid:string;pmid:string;doi:string;article_title:string;authors:string[];journal:string;year:string;source_url:string;license_url:string;copyright_notice:string;modification_notice:string}
type Observation = {id:string;section:string;text:string;locator:string}
type EvidenceReport = {alignment:Alignment[];case_id:string;title:string;source:EvidenceSource;evidence:Observation[]}
type LiveComparison = {state:string;message:string;model:string|null;effective_method:Method|null;dispositions:{pmid:string;pmcid:string|null;state:string}[];observations:EvidenceReport[];citations:{evidence_id:string;matched_terms:string[]}[]}
const evidenceLabels:Record<string,string> = {screened:'Screened for private preview',identity_unverified:'PMC identity or DOI unavailable',identity_mismatch:'Source identifiers differ',source_not_available:'Source unavailable',license_not_cc_by_4:'CC BY 4.0 not confirmed',oa_status_unverified:'Open-access status not confirmed',publication_notice_or_series:'Publication-status or case-series signal',unsupported_case_structure:'Case structure or language not supported',adult_scope_or_privacy_unverified:'Adult scope or privacy screen not passed',publication_consent_unverified:'Direct written publication consent not confirmed',no_minimized_matching_observations:'No short matching observations passed screening',attribution_incomplete:'Attribution incomplete',source_changed:'Source changed between requests',full_text_unavailable:'Full text unavailable',invalid_source:'Invalid source response'}
const examples = [
  ['Hearing loss','hearing loss, vertigo, vertebral artery dissection'],
  ['Near-fainting','syncope, aortic stenosis'],
  ['Skin lesions','target lesions, erythema multiforme'],
  ['Abdominal swelling','abdominal distension, ascites'],
]
const stateLabels:Record<string,string>={ok:'Returned',partial:'Partial response',timeout:'Timed out',rate_limited:'Rate limited',blocked:'Access blocked',unavailable:'Unavailable',invalid_response:'Invalid response'}

export default function LiveSearch({availableMethods,request,publicDemo=false}:{publicDemo?:boolean;availableMethods:Method[];request:<T>(path:string,init?:RequestInit)=>Promise<T>}) {
  const [keywords,setKeywords]=useState('')
  const [confirmed,setConfirmed]=useState(false)
  const [remote,setRemote]=useState(false)
  const [method,setMethod]=useState<Method>(availableMethods.includes('hybrid')?'hybrid':'bm25')
  const [loading,setLoading]=useState(false)
  const [response,setResponse]=useState<LiveResponse|null>(null)
  const [submitted,setSubmitted]=useState('')
  const [error,setError]=useState('')
  const [selected,setSelected]=useState<string[]>([])
  const [preview,setPreview]=useState(false)
  const [comparing,setComparing]=useState(false)
  const [comparison,setComparison]=useState<LiveComparison|null>(null)
  const [compareError,setCompareError]=useState('')
  const [expired,setExpired]=useState(false)
  const busy=loading||comparing
  const active=useRef<AbortController|null>(null)
  const input=useRef<HTMLTextAreaElement|null>(null)
  const screeningHeading=useRef<HTMLHeadingElement|null>(null)
  const resultsHeading=useRef<HTMLHeadingElement|null>(null)
  const outcomeHeading=useRef<HTMLHeadingElement|null>(null)
  const chosen=response?.results.filter(a=>selected.includes(a.pmid))??[]
  const canScreen=!publicDemo&&Boolean(response?.search_id)&&!expired
  const topics=publicDemo?[...examples,['Dry cough','dry cough, organizing pneumonia'],['Chest pain','chest pain, pneumothorax']]:examples
  const reviewSelection=()=>screeningHeading.current?.focus()
  function resetResults(){setExpired(false);setResponse(null);setSubmitted('');setSelected([]);setPreview(false);setComparison(null);setCompareError('')}
  useEffect(()=>()=>active.current?.abort(),[])
  function edit(value:string) {setKeywords(value);setConfirmed(false);setRemote(false);setError('');resetResults()}
  function clear(){edit('');input.current?.focus()}
  async function search(e:FormEvent<HTMLFormElement>){
    e.preventDefault()
    if(busy||!confirmed||!remote||keywords.trim().length<3)return
    const controller=new AbortController()
    active.current=controller
    setError('');setExpired(false);setResponse(null);setSelected([]);setPreview(false);setComparison(null);setCompareError('');setSubmitted(keywords.trim());setLoading(true)
    try{
      const result=await request<LiveResponse>('/api/live/search',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({keywords,fictional_only:confirmed,remote_ok:remote,method}),signal:controller.signal})
      if(!controller.signal.aborted){setResponse(result);requestAnimationFrame(()=>resultsHeading.current?.focus({preventScroll:true}))}
    }catch(e){if(!controller.signal.aborted)setError(e instanceof Error?e.message:'Live search unavailable. Offline search remains available.')}
    finally{if(!controller.signal.aborted)setLoading(false)}
  }
  async function compare(){
    if(busy||!preview||!canScreen||!response?.search_id||!selected.length)return
    const controller=new AbortController()
    active.current=controller
    setComparing(true);setComparison(null);setCompareError('')
    try {
      const data=await request<LiveComparison>('/api/live/compare',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({search_id:response.search_id,pmids:selected,preview_ok:preview}),signal:controller.signal})
      if(!controller.signal.aborted){setComparison(data);requestAnimationFrame(()=>outcomeHeading.current?.focus())}
    }catch(e){if(!controller.signal.aborted){
      setCompareError(e instanceof Error?e.message:'Evidence preview unavailable. Publication links remain available.')
      if(e instanceof Error && 'status' in e && e.status===409){setExpired(true);setSelected([]);setConfirmed(false);setRemote(false)}
    }}
    finally{if(!controller.signal.aborted){setComparing(false);setPreview(false)}}
  }
  function toggle(pmid:string){
    setSelected(prev=>prev.includes(pmid)?prev.filter(p=>p!==pmid):prev.length<2?[...prev,pmid]:prev)
    setComparison(null);setCompareError('');setPreview(false)
  }
  return <>
    <div className="notice live-notice"><span className="notice-icon" aria-hidden="true">i</span><div><strong>Online literature discovery.</strong> {publicDemo?"Choose an approved example topic. The hosting service and Europe PMC may log requests. Only publication metadata is returned; no full text, source screening or clinical advice. No personal data is accepted.":"Search sends your keywords to Europe PMC and PubMed; providers may log requests. Use hypothetical features only, never real patient information. Screening sends selected publication IDs to PMC and compares eligible text locally. Private research only; not for diagnosis, treatment or public release."}</div></div>
    <section className="search-panel" aria-labelledby="live-title">
      <div className="section-head"><div><h2 id="live-title">Search published literature</h2><p>{publicDemo?"Choose an example topic to query the live publication index.":"Combine up to four hypothetical clinical features using commas."}</p></div><button type="button" className="text-button" onClick={clear} disabled={busy}>Clear workspace</button></div>
      <form onSubmit={search}>
        <label className="field-label" htmlFor="live-keywords">Clinical keyword phrases</label>
        <textarea id="live-keywords" ref={input} value={keywords} rows={2} maxLength={120} onChange={e=>edit(e.target.value)} disabled={busy} required readOnly={publicDemo} placeholder={publicDemo?"Choose a topic below":"e.g. sudden hearing loss, vertigo"}/>
        <div className="input-meta"><span>{publicDemo?"Supplied topics only":"1–4 phrases · 1–5 words per phrase · letters only"}</span><span>{keywords.length}/120</span></div>
        <div className="samples"><span>Try:</span>{topics.map(([label,value])=><button key={label} type="button" disabled={busy} onClick={()=>{edit(value);input.current?.focus()}}>{label}</button>)}</div>
        <div className="retrieval-control"><label className="field-label" htmlFor="live-method">Title ranking</label><select id="live-method" value={method} onChange={e=>{setMethod(e.target.value as Method);resetResults()}} disabled={busy}>{(Object.keys(methods) as Method[]).map(m=><option key={m} value={m} disabled={!availableMethods.includes(m)}>{methods[m]}</option>)}</select><small>{publicDemo?"Rank deduplicated titles on the hosted CPU.":"Rank deduplicated titles locally; hybrid uses a small context adjustment."} No full text is downloaded during discovery.</small></div>
        <div className="search-actions"><div className="live-confirmations">
          <label className="consent"><input type="checkbox" checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/><span>These are fictional, non-identifying search terms.</span></label>
          <label className="consent"><input type="checkbox" checked={remote} disabled={busy} onChange={e=>setRemote(e.target.checked)}/><span>I agree to send these keyword phrases to {publicDemo?"Europe PMC":"Europe PMC and PubMed"}.</span></label>
        </div><button className="primary" type="submit" disabled={busy||!confirmed||!remote||keywords.trim().length<3}>{loading?'Searching providers…':'Search live literature'} <span aria-hidden="true">→</span></button></div>
        {error&&<div className="error" role="alert">{error}</div>}
      </form>
    </section>
    <div className="workspace">
      <section className="results" aria-labelledby="live-results">
        <div className="workspace-heading"><div><h2 id="live-results" ref={resultsHeading} tabIndex={-1}>Publication results</h2><p>{response?response.state==='unavailable'?'Providers unavailable':`${response.results.length} shown · ${response.candidate_count} distinct candidates`:publicDemo?'Search the live Europe PMC index.':'Search both literature providers.'}</p></div><span className="pill">{methods[response?.effective_method??method]}</span></div>
        {canScreen&&response!.results.length>0&&<div className="selection-bar"><div><strong aria-live="polite">{selected.length} of 2 selected</strong><small>{selected.length?'Review your selection before fetching evidence.':'Select reports with PMC and DOI identifiers.'}</small></div><button type="button" className="evidence-button" disabled={!selected.length||busy} onClick={reviewSelection}>Review selection →</button></div>}
        <div aria-live="polite">
          {loading?<div className="empty"><h3>Searching live literature…</h3><p>{publicDemo?"Waiting for Europe PMC and hosted title ranking.":"Waiting for the two providers and local title ranking."}</p></div>:response===null?<div className="empty"><h3>Discover published case reports</h3><p>{publicDemo?"Select an example topic.":"Enter hypothetical keywords or try an example."}</p></div>:<>
            {response.state==='partial'&&<p className="retrieval-warning">One or more providers returned incomplete or unavailable results. Any available candidates are shown below.</p>}
            {response.warning&&<p className="retrieval-warning">{response.warning}</p>}
            {response.cached&&<p className="source-note">Recent result for this public topic (cached for up to five minutes).</p>}<p className="search-context">Search terms: <span>{submitted}</span></p>
            {response.results.length===0?<div className="empty"><h3>{response.state==='unavailable'?'Live search unavailable':response.candidate_count?'No matching titles':'No eligible bibliographic candidates'}</h3><p>{response.state==='unavailable'?'You can continue using offline search. No fictional results have been substituted.':response.candidate_count?'Try semantic ranking if available, or shorter search phrases.':'Try a different hypothetical query. This does not establish absence of medical literature.'}</p></div>:response.results.map(article=><article className={'match live-match '+(selected.includes(article.pmid)?'selected':'')} key={article.pmid}>
              <div className="match-meta"><span className="rank">#{article.rank}</span><span>PMID {article.pmid}</span><span className="metadata-label">Metadata only</span></div>
              <h3>{article.title}</h3>
              <p className="bibliography">{[article.authors,article.journal,article.year].filter(Boolean).join(' · ')}</p>
              <div className="tags">{article.providers.map(p=><span key={p}>{providers[p]}</span>)}</div>
              <p className="source-note">Evidence not reviewed · {article.oa_reported===true?'OA flag reported, reuse not verified':'Reuse rights not verified'}</p>
              <div className="match-footer"><span>{article.matched_terms.length} title keyword overlaps</span><div className="source-links"><a href={article.source_url} target="_blank" rel="noreferrer">View PubMed ↗</a>{article.pmcid&&<a href={'https://pmc.ncbi.nlm.nih.gov/articles/'+article.pmcid+'/'} target="_blank" rel="noreferrer">View PMC ↗</a>}</div></div>
              {!publicDemo&&(article.pmcid&&article.doi?<label className="consent live-evidence-select"><input type="checkbox" checked={selected.includes(article.pmid)} disabled={!canScreen||busy||(!selected.includes(article.pmid)&&selected.length>=2)} onChange={()=>toggle(article.pmid)}/><span>{selected.includes(article.pmid)?'Selected for screening':'Select for evidence screening'}</span></label>:<p className="source-note">Evidence screening requires a PMC identifier and DOI.</p>)}
              {article.doi&&<p className="source-note live-doi">DOI: {article.doi}</p>}
            </article>)}
          </>}
        </div>
      </section>
      <aside className="side-stack">
        {!publicDemo&&<section className="detail-panel screening-panel" aria-labelledby="live-rag-title">
          <div className="workspace-heading"><div><h2 id="live-rag-title" ref={screeningHeading} tabIndex={-1}>Evidence screening</h2><p>Private, source-grounded comparison</p></div></div>
          {expired?<><p className="error" role="alert">{compareError}</p><button type="button" className="evidence-button return-search" onClick={()=>input.current?.focus()}>Return to search ↑</button></>:!canScreen?<div className="empty detail-empty"><h3>No publications selected</h3><p>Search first, then choose up to two reports with PMC and DOI identifiers. Metadata alone is not evidence.</p></div>:<>
          <div className="screening-summary"><strong>{selected.length} of 2 selected</strong><small>Only these publication IDs will be sent to PMC.</small></div>
          {chosen.length===0?<p className="source-note">Select a report to check its license, publication consent and matching observations.</p>:<ul className="chosen-list">{chosen.map(a=><li key={a.pmid}><div><small>PMID {a.pmid}</small><strong>{a.title}</strong></div><button type="button" className="text-button" disabled={busy} aria-label={'Remove PMID '+a.pmid} onClick={()=>toggle(a.pmid)}>Remove</button></li>)}</ul>}
          <label className="consent live-preview-consent"><input type="checkbox" checked={preview} disabled={busy||!selected.length} onChange={e=>setPreview(e.target.checked)}/><span>I agree to fetch selected PMC publications for private research. Automated screening is not independent consent, privacy, or clinical review.</span></label>
          <button type="button" className="primary full-width" disabled={busy||!preview||!selected.length} onClick={compare}>{comparing?'Screening and comparing…':'Screen & compare evidence'} </button>
          <div role="status" aria-live="polite">{comparing&&<p className="rag-state">Checking source rights and identity, then running local inference. This may take a minute or longer.</p>}</div>
          {compareError&&<p className="error" role="alert">{compareError}</p>}
          {comparison&&<div className="comparison-outcome">
            <h3 ref={outcomeHeading} tabIndex={-1}>Screening outcome</h3>
            <p className="rag-state" role="status">{comparison.message}</p>
            {comparison.dispositions.map(d=><div className="provider-row" key={d.pmid}><div className="disposition"><strong>PMID {d.pmid}</strong><span className={d.state==='screened'?'published':'hold-label'}>{evidenceLabels[d.state]||stateLabels[d.state]||'Source could not be screened'}</span></div></div>)}
            {comparison.model&&<p className="rag-meta">{comparison.model}{comparison.effective_method?' · '+methods[comparison.effective_method]:''} · Source-selection only</p>}
            {comparison.observations.map(report=><article className="source-card" key={report.case_id}>
              <h3>{report.title}</h3><p>{report.source.authors.join(', ')} · {report.source.journal} · {report.source.year}</p>
              <EvidenceMap rows={report.alignment} onOpen={focusPassage} live/>
              <div className="evidence-list">{[...report.evidence].sort((a,b)=>Number(comparison.citations.some(c=>c.evidence_id===b.id))-Number(comparison.citations.some(c=>c.evidence_id===a.id))).map(p=>{const cite=comparison.citations.find(c=>c.evidence_id===p.id);return <div className="passage" tabIndex={-1} id={p.id} key={p.id}><div><strong>{p.id}</strong><span className={cite?'published':'metadata-label'}>{cite?'AI-selected citation':'Screened observation'}</span></div><p>{p.text}</p><small className="locator">{p.locator}</small>{cite&&<p className="source-note">Context-matched features (heuristic): {cite.matched_terms.join(', ')}</p>}</div>})}</div>
              <div className="source-links"><a href={report.source.source_url} target="_blank" rel="noreferrer">Original PMC report ↗</a><a href={report.source.license_url} target="_blank" rel="noreferrer">CC BY 4.0 ↗</a></div>
              <p>{report.source.copyright_notice} · {report.source.modification_notice}</p>
            </article>)}
            <p className="source-note">No public-release approval. Excerpts may remain linkable to the original report. Rankings and shared terms are not clinical probabilities.</p>
          </div>}
          </>}
        </section>}
        <section className="detail-panel provider-panel" aria-labelledby="provider-title">
        <div className="workspace-heading"><div><h2 id="provider-title">Search providers</h2><p>Official publication metadata APIs</p></div></div>
        {(publicDemo?['europe_pmc'] as Provider[]:['europe_pmc','pubmed'] as Provider[]).map(p=>{
          const state=response?.provider_status.find(s=>s.provider===p)
          return <div className="provider-row" key={p}><div className="provider-head"><strong>{providers[p]}</strong><span className={state?.state==='ok'?'published':state?'fictional':'pill'}>{state?stateLabels[state.state]||'Unavailable':loading?'Searching…':'Ready'}</span></div>
            {state&&<small>{state.total_hits===null?'Hit count unavailable':`${state.total_hits.toLocaleString()} reported hits`} · {state.accepted}/{state.returned} returned records passed metadata screening</small>}
          </div>
        })}
        {response&&<div className="limits"><strong>Deduplicated candidate pool</strong><p>{response.candidate_count} distinct PMIDs · {response.ranked_count} ranked by title. {response.conflicting_pmids>0?`${response.conflicting_pmids} conflicting identifier records excluded.`:''} {response.status_notice_pmids>0?`${response.status_notice_pmids} publication-status notices excluded.`:''} Up to eight are displayed. {!publicDemo&&"Provider totals overlap and are not additive."}</p></div>}
        <div className="limits"><strong>Evidence scope</strong><p>Publication type and identifiers are checked against returned metadata. This does not establish clinical relevance, current publication status or reuse permission. {publicDemo?"Public results are bibliographic metadata, not clinical evidence. Source screening and federated comparison remain in the local installation.":"Selected PMC publications may be screened for a separate private evidence comparison. Holds and failed requests never become citations. Offline cases remain unchanged."}</p></div>{publicDemo&&<div className="limits"><strong>Explore the original index</strong><p><a href={"https://pubmed.ncbi.nlm.nih.gov/?term="+encodeURIComponent(submitted||"case reports")} target="_blank" rel="noreferrer">Search PubMed directly ↗</a></p><p><a href="https://www.ebi.ac.uk/about/terms-of-use/" target="_blank" rel="noreferrer">EMBL-EBI terms of use ↗</a> · <a href="https://www.ncbi.nlm.nih.gov/home/about/policies/" target="_blank" rel="noreferrer">NCBI policies ↗</a></p></div>}
        </section>
      </aside>
    </div>
  </>
}
