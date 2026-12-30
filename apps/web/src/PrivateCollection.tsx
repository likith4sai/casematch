import {useRef, useState} from 'react'

export type Collection = {
  revision:string
  reports:{id:string;title:string;filename:string;locator:string;passages:number}[]
  passage_count:number
}
type MutationResult = {collection:Collection;added?:number;duplicates?:number}
type Request = <T>(path:string, init?:RequestInit)=>Promise<T>

const sample = [
  'title,text',
  '"Fictional respiratory case","The adult reported persistent dry cough and exertional dyspnea. CT showed patchy ground-glass opacities."',
  '"Fictional febrile case","The adult had fever, productive cough and chest discomfort. No vomiting was reported."',
  '"Fictional auditory case","The adult reported sudden left-sided hearing impairment and vertigo. Audiometry was performed."',
  '"Fictional abdominal case","The adult reported abdominal distension and vomiting. Ultrasound was planned."'
].join('\n')

export default function PrivateCollection({collection,request,disabled,onBusy,onCollection,onRefresh,onView}:{
  collection:Collection;request:Request;disabled:boolean;onBusy:(busy:boolean)=>void
  onCollection:(collection:Collection)=>void;onRefresh:()=>Promise<void>;onView:(id:string)=>void
}) {
  const input = useRef<HTMLInputElement>(null)
  const [count,setCount] = useState(0)
  const [confirmed,setConfirmed] = useState(false)
  const [message,setMessage] = useState('')
  const [error,setError] = useState('')
  const [pending,setPending] = useState<string|null>(null)
  async function mutate(path:string,fields:object,label:string) {
    if(disabled) return
    onBusy(true);setError('');setMessage('');setPending(null)
    try {
      const data=await request<MutationResult>('/api/private/'+path,{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({revision:collection.revision,fictional_only:true,...fields})})
      onCollection(data.collection)
      setMessage(path==='import'? 'Imported '+data.added+' report(s). '+data.duplicates+' duplicate(s) skipped.':label)
      if(input.current) input.current.value=''
      setCount(0);setConfirmed(false)
    } catch(e) {
      setError(e instanceof Error?e.message:'Collection request failed.')
      if((e as {status?:number})?.status===409) await onRefresh().catch(()=>{})
    } finally {onBusy(false)}
  }
  async function importFiles() {
    if(disabled||!confirmed||!input.current?.files) return
    const files=Array.from(input.current.files)
    setError('')
    if(!files.length||files.length>5||files.some(f=>f.size>65536||!/[.](txt|csv)$/i.test(f.name))) {
      setError('Select 1–5 TXT or CSV files, up to 64 KiB each.');return
    }
    onBusy(true)
    let texts:{name:string;text:string}[]
    try {
      const decoder=new TextDecoder('utf-8',{fatal:true})
      texts=await Promise.all(files.map(async f=>({name:f.name,text:decoder.decode(await f.arrayBuffer())})))
    } catch {
      setError('Could not read all selected files as valid UTF-8.');onBusy(false);return
    }
    await mutate('import',{files:texts},'Reports imported.')
  }
  async function refresh() {
    if(disabled) return
    onBusy(true);setError('');setMessage('')
    try { await onRefresh();setMessage('Collection refreshed.') }
    catch {setError('Could not refresh the collection.')}
    finally {onBusy(false)}
  }
  return <section className="search-panel private-panel" aria-labelledby="collection-title">
    <div className="section-head">
      <div><h2 id="collection-title">Your case collection</h2><p>{collection.reports.length}/50 reports · {collection.passage_count}/600 passages · In-memory session</p></div>
      <div className="case-actions">
        <button type="button" className="text-button" disabled={disabled} onClick={refresh}>Refresh</button>
        <button type="button" className="text-button danger-text" disabled={disabled||!collection.reports.length} onClick={()=>setPending('all')}>Clear collection</button>
      </div>
    </div>
    <div className="import-layout">
      <div className="import-input">
        <label className="field-label" htmlFor="report-files">Import fictional case reports</label>
        <input id="report-files" ref={input} type="file" accept=".txt,.csv" multiple disabled={disabled} onChange={e=>{setCount(e.target.files?.length??0);setConfirmed(false);setError('')}}/>
        <p className="source-note">TXT: one report per file. CSV: header <code>title,text</code>, one report per record. UTF-8 only. Up to 5 files and 64 KiB per file.</p>
        <label className="consent"><input type="checkbox" disabled={disabled} checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/><span>These reports are fictional and contain no identifying information.</span></label>
        <div className="case-actions import-actions">
          <button type="button" className="primary" disabled={disabled||!confirmed||!count} onClick={importFiles}>Import {count||''} {count===1?'file':'files'}</button>
          <button type="button" className="evidence-button" disabled={disabled} onClick={()=>mutate('import',{files:[{name:'fictional-samples.csv',text:sample}]},'Samples loaded.')}>Load 4 fictional examples</button>
        </div>
      </div>
      <div className="private-boundary"><h3>Local processing only</h3><p>Files are read into this local process. Live providers and Qwen are disabled in this mode.</p><p>Reports stay in memory until removed, the session ends, the server stops, or the session expires. Reload and unlock to resume before expiration.</p></div>
    </div>
    {pending&&<div className="finding-difference"><strong>{pending==='all'?'Remove all reports and indexes?':'Remove this report and its indexed passages?'}</strong><p>The app will clear the associated search results. Your original files are unchanged.</p><div className="case-actions"><button className="evidence-button danger-text" disabled={disabled} onClick={()=>mutate(pending==='all'?'clear':'remove',pending==='all'?{}:{id:pending},pending==='all'?'Collection cleared.':'Report removed.')}>Confirm removal</button><button className="text-button" onClick={()=>setPending(null)}>Cancel</button></div></div>}
    <div aria-live="polite">{disabled&&<p className="rag-meta">Workspace busy…</p>}{message&&<p className="rag-state">{message}</p>}{error&&<p role="alert" className="error">{error}</p>}</div>
    <div className="collection-list">
      {collection.reports.length===0?<p className="empty-collection">No reports in this session. Import your fictional files or load the examples to start searching.</p>:
        collection.reports.map(report=><div className="collection-row" key={report.id}><div><strong>{report.title}</strong><small>{report.filename} · {report.locator} · {report.passages} {report.passages===1?'passage':'passages'}</small></div><div className="case-actions"><button type="button" className="text-button" disabled={disabled} onClick={()=>onView(report.id)}>View report</button><button type="button" className="text-button danger-text" disabled={disabled} aria-label={'Remove '+report.title} onClick={()=>setPending(report.id)}>Remove</button></div></div>)}
    </div>
  </section>
}
