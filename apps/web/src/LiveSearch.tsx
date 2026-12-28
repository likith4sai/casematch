import {useEffect, useRef, useState} from 'react'
import type {FormEvent} from 'react'

type Method = 'bm25'|'semantic'|'hybrid'
type Provider = 'europe_pmc'|'pubmed'
const providers:Record<Provider,string> = {europe_pmc:'Europe PMC',pubmed:'PubMed'}
const methods:Record<Method,string> = {bm25:'BM25',semantic:'BGE semantic',hybrid:'Hybrid (BM25 + BGE)'}
type ProviderStatus = {provider:Provider;state:string;total_hits:number|null;returned:number;accepted:number}
type Article = {rank:number;pmid:string;pmcid:string|null;doi:string|null;title:string;authors:string;journal:string;year:string;providers:Provider[];provider_ranks:Partial<Record<Provider,number>>;oa_reported:boolean|null;source_url:string;matched_terms:string[];evidence_available:false}
type LiveResponse = {state:'ok'|'partial'|'unavailable';provider_status:ProviderStatus[];candidate_count:number;ranked_count:number;conflicting_pmids:number;status_notice_pmids:number;requested_method:Method;effective_method:Method;warning:string|null;results:Article[]}
const examples = [
  ['Hearing loss','sudden hearing loss, vertigo'],
  ['Near-fainting','syncope, aortic stenosis'],
  ['Skin lesions','target lesions, erythema multiforme'],
  ['Abdominal swelling','abdominal distension, ascites'],
]
const stateLabels:Record<string,string>={ok:'Returned',partial:'Partial response',timeout:'Timed out',rate_limited:'Rate limited',blocked:'Access blocked',unavailable:'Unavailable',invalid_response:'Invalid response'}

export default function LiveSearch({availableMethods,request}:{availableMethods:Method[];request:<T>(path:string,init?:RequestInit)=>Promise<T>}) {
  const [keywords,setKeywords]=useState('')
  const [confirmed,setConfirmed]=useState(false)
  const [remote,setRemote]=useState(false)
  const [method,setMethod]=useState<Method>(availableMethods.includes('hybrid')?'hybrid':'bm25')
  const [loading,setLoading]=useState(false)
  const [response,setResponse]=useState<LiveResponse|null>(null)
  const [submitted,setSubmitted]=useState('')
  const [error,setError]=useState('')
  const active=useRef<AbortController|null>(null)
  const input=useRef<HTMLTextAreaElement|null>(null)
  useEffect(()=>()=>active.current?.abort(),[])
  function edit(value:string) {setKeywords(value);setConfirmed(false);setRemote(false);setError('')}
  function clear(){edit('');setResponse(null);setSubmitted('');input.current?.focus()}
  async function search(e:FormEvent<HTMLFormElement>){
    e.preventDefault()
    if(loading||!confirmed||!remote||keywords.trim().length<3)return
    const controller=new AbortController()
    active.current=controller
    setError('');setResponse(null);setSubmitted(keywords.trim());setLoading(true)
    try{
      const result=await request<LiveResponse>('/api/live/search',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({keywords,fictional_only:confirmed,remote_ok:remote,method}),signal:controller.signal})
      if(!controller.signal.aborted)setResponse(result)
    }catch(e){if(!controller.signal.aborted)setError(e instanceof Error?e.message:'Live search unavailable. Offline search remains available.')}
    finally{if(!controller.signal.aborted)setLoading(false)}
  }
  return <>
    <div className="notice live-notice"><span className="notice-icon" aria-hidden="true">i</span><div><strong>Online literature discovery.</strong> Only the clinical keyword phrases you enter here are sent to Europe PMC and PubMed. The providers may process or log requests. Do not enter names, dates, IDs or real patient information. Results contain publication metadata only; no clinical evidence or AI comparison is generated from them.</div></div>
    <section className="search-panel" aria-labelledby="live-title">
      <div className="section-head"><div><h2 id="live-title">Search published literature</h2><p>Combine up to four hypothetical clinical features using commas.</p></div><button type="button" className="text-button" onClick={clear} disabled={loading}>Clear workspace</button></div>
      <form onSubmit={search}>
        <label className="field-label" htmlFor="live-keywords">Clinical keyword phrases</label>
        <textarea id="live-keywords" ref={input} value={keywords} rows={3} maxLength={120} onChange={e=>edit(e.target.value)} disabled={loading} required placeholder="e.g. sudden hearing loss, vertigo"/>
        <div className="input-meta"><span>1–4 phrases · 1–5 words per phrase · letters only</span><span>{keywords.length}/120</span></div>
        <div className="samples"><span>Try:</span>{examples.map(([label,value])=><button key={label} type="button" disabled={loading} onClick={()=>{edit(value);input.current?.focus()}}>{label}</button>)}</div>
        <div className="retrieval-control"><label className="field-label" htmlFor="live-method">Title ranking</label><select id="live-method" value={method} onChange={e=>setMethod(e.target.value as Method)} disabled={loading}>{(Object.keys(methods) as Method[]).map(m=><option key={m} value={m} disabled={!availableMethods.includes(m)}>{methods[m]}</option>)}</select><small>Rank the deduplicated publication titles locally. Abstracts and full text are not downloaded.</small></div>
        <div className="search-actions"><div className="live-confirmations">
          <label className="consent"><input type="checkbox" checked={confirmed} disabled={loading} onChange={e=>setConfirmed(e.target.checked)}/><span>These are fictional, non-identifying search terms.</span></label>
          <label className="consent"><input type="checkbox" checked={remote} disabled={loading} onChange={e=>setRemote(e.target.checked)}/><span>I agree to send these keyword phrases to Europe PMC and PubMed.</span></label>
        </div><button className="primary" type="submit" disabled={loading||!confirmed||!remote||keywords.trim().length<3}>{loading?'Searching providers…':'Search live literature'} <span aria-hidden="true">→</span></button></div>
        {error&&<div className="error" role="alert">{error}</div>}
      </form>
    </section>
    <div className="workspace">
      <section className="results" aria-labelledby="live-results">
        <div className="workspace-heading"><div><h2 id="live-results">Publication results</h2><p>{response?response.state==='unavailable'?'Providers unavailable':`${response.results.length} shown · ${response.candidate_count} distinct candidates`:'Search both literature providers.'}</p></div><span className="pill">{methods[response?.effective_method??method]}</span></div>
        <div aria-live="polite">
          {loading?<div className="empty"><h3>Searching live literature…</h3><p>Waiting for the two providers and local title ranking.</p></div>:response===null?<div className="empty"><div className="empty-symbol" aria-hidden="true">⌕</div><h3>Discover published case reports</h3><p>Enter hypothetical keywords or try an example.</p></div>:<>
            {response.state==='partial'&&<p className="retrieval-warning">One or more providers returned incomplete or unavailable results. Any available candidates are shown below.</p>}
            {response.warning&&<p className="retrieval-warning">{response.warning}</p>}
            <p className="search-context">Search terms: <span>{submitted}</span></p>
            {response.results.length===0?<div className="empty"><h3>{response.state==='unavailable'?'Live search unavailable':response.candidate_count?'No matching titles':'No eligible bibliographic candidates'}</h3><p>{response.state==='unavailable'?'You can continue using offline search. No fictional results have been substituted.':response.candidate_count?'Try semantic ranking if available, or shorter search phrases.':'Try a different hypothetical query. This does not establish absence of medical literature.'}</p></div>:response.results.map(article=><article className="match live-match" key={article.pmid}>
              <div className="match-meta"><span className="rank">#{article.rank}</span><span>PMID {article.pmid}</span><span className="published">Case-report metadata</span></div>
              <h3>{article.title}</h3>
              <p className="bibliography">{[article.authors,article.journal,article.year].filter(Boolean).join(' · ')}</p>
              <div className="tags">{article.providers.map(p=><span key={p}>{providers[p]}</span>)}</div>
              <p className="source-note">Evidence not reviewed · {article.oa_reported===true?'OA flag reported, reuse not verified':'Reuse rights not verified'}</p>
              <div className="match-footer"><span>{article.matched_terms.length} title keyword overlaps</span><div className="source-links"><a href={article.source_url} target="_blank" rel="noreferrer">View PubMed ↗</a>{article.pmcid&&<a href={'https://pmc.ncbi.nlm.nih.gov/articles/'+article.pmcid+'/'} target="_blank" rel="noreferrer">View PMC ↗</a>}</div></div>
              {article.doi&&<p className="source-note live-doi">DOI: {article.doi}</p>}
            </article>)}
          </>}
        </div>
      </section>
      <aside className="detail-panel" aria-labelledby="provider-title">
        <div className="workspace-heading"><div><h2 id="provider-title">Search providers</h2><p>Official publication metadata APIs</p></div></div>
        {(['europe_pmc','pubmed'] as Provider[]).map(p=>{
          const state=response?.provider_status.find(s=>s.provider===p)
          return <div className="provider-row" key={p}><div className="provider-head"><strong>{providers[p]}</strong><span className={state?.state==='ok'?'published':state?'fictional':'pill'}>{state?stateLabels[state.state]||'Unavailable':loading?'Searching…':'Ready'}</span></div>
            {state&&<small>{state.total_hits===null?'Hit count unavailable':`${state.total_hits.toLocaleString()} reported hits`} · {state.accepted}/{state.returned} returned records passed metadata screening</small>}
          </div>
        })}
        {response&&<div className="limits"><strong>Deduplicated candidate pool</strong><p>{response.candidate_count} distinct PMIDs · {response.ranked_count} ranked by title. {response.conflicting_pmids>0?`${response.conflicting_pmids} conflicting identifier records excluded.`:''} {response.status_notice_pmids>0?`${response.status_notice_pmids} publication-status notices excluded.`:''} Up to eight are displayed. Provider totals overlap and are not additive.</p></div>}
        <div className="limits"><strong>Evidence scope</strong><p>Publication type and identifiers are checked against returned metadata. This does not establish clinical relevance, current publication status or reuse permission. Live results cannot be used by the evidence comparison feature yet. Switch to offline cases for the existing private RAG preview.</p></div>
      </aside>
    </div>
  </>
}
