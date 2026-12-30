import {useEffect, useRef, useState} from 'react'

type Span = {start:number; end:number; text:string}
type Mention = {
  concept:string; kind:string; state:string; span:Span
  cue?:Span; onset?:Span; duration?:Span; side?:Span
}
const labels:Record<string,string> = {
  undocumented:'Not documented / unknown', present:'Reported', absent:'Negated', historical:'History',
  historical_absent:'History denied', other:'Other person', uncertain:'Uncertain',
  performed:'Performed', planned:'Planned / pending', not_performed:'Not performed',
  mentioned:'Mention only'
}
type Props = {publicDemo?:boolean;query:string; request:<T>(path:string, init?:RequestInit)=>Promise<T>}

export default function FeatureReview({query,request,publicDemo=false}:Props) {
  const [items,setItems] = useState<Mention[]|null>(null)
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState(false)
  const controller = useRef<AbortController|null>(null)
  useEffect(()=>()=>controller.current?.abort(),[])
  async function review(){
    if (items) {setItems(null); return}
    const current = new AbortController()
    controller.current=current
    setBusy(true)
    setError(false)
    try {
      const result=await request<{features:Mention[]}>('/api/features',{
        method:'POST',headers:{'Content-Type':'application/json'},signal:current.signal,
        body:JSON.stringify({query,fictional_only:true})
      })
      if(!current.signal.aborted) setItems(result.features)
    } catch {
      if(!current.signal.aborted) setError(true)
    } finally {
      if(!current.signal.aborted) setBusy(false)
    }
  }
  const chars=Array.from(query)
  return <section className="feature-review" aria-label="Feature review">
    <button type="button" className="text-button" onClick={review} aria-expanded={items!==null}
      aria-controls="feature-list" disabled={busy}>
      {busy?'Reading description…':items?'Hide feature review':publicDemo?'Review extracted features':'Review extracted features locally'}
    </button>
    <div id="feature-list" aria-live="polite">
      {error&&<p role="alert">Feature review unavailable. You can still search.</p>}
      {items&&<>
        <p>Rule-based preview. Check the highlighted words and context. Missing details are unknown.
          This preview does not change ranking or send terms to literature providers.</p>
        {items.length===0&&<p>No supported terms recognized. The vocabulary is limited.</p>}
        {items.map(({span,concept,state,kind,cue,onset,duration,side})=>
          <details key={span.start}>
            <summary><strong>{concept}</strong> · {labels[state]??state}
              {[onset,side,duration].map(x=>x && <span key={x.start}> · {x.text}</span>)}
            </summary>
            <p>{kind} · {span.start+1}–{span.end}{cue&&<> · Cue “{cue.text}”</>}</p>
            <p>{chars.slice(0,span.start).join('')}<mark>{span.text}</mark>{chars.slice(span.end).join('')}</p>
          </details>)}
      </>}
    </div>
  </section>
}
