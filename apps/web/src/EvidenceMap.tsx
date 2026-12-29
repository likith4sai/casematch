type Mention = {state:string; side?:string; onset?:string; duration?:string}
export type Alignment = {
  concept:string
  relation:'shared'|'both_absent'|'opposite'|'different_side'|'mixed'|'context'|'unmentioned'
  requested:Mention[]
  observed:(Mention & {evidence_id:string})[]
}

const statuses:Record<Alignment['relation'],string> = {
  shared:'Shared finding', both_absent:'Both negative', opposite:'Opposite findings',
  different_side:'Different side', mixed:'Mixed wording', context:'Check context', unmentioned:'Not found'
}
const states:Record<string,string> = {
  undocumented:'Not documented / unknown', present:'Reported', absent:'Explicitly absent', historical:'History',
  historical_absent:'History denied', uncertain:'Uncertain', other:'Other person',
  performed:'Performed', planned:'Planned or pending', not_performed:'Not performed', mentioned:'Mentioned'
}
const names:Record<string,string> = {ct:'CT', mri:'MRI', ecg:'ECG', 'ct angiography':'CT angiography'}
function describe(m:Mention) {
  return [states[m.state] ?? 'Unclear',m.onset,m.side,m.duration].filter(Boolean).join(' · ')
}

export function focusPassage(id:string) {
  const target = document.getElementById(id)
  target?.focus({preventScroll:true})
  target?.scrollIntoView({block:'center'})
}

export function EvidenceMap({rows, onOpen, live=false}:{
  rows:Alignment[]; onOpen:(id:string)=>void; live?:boolean
}) {
  if (!rows.length) return <p className="source-note">No recognised features to compare. Review the passages directly.</p>
  return <div className={'evidence-map'+(live?' compact-map':'')}>
    <table>
      <caption className="sr-only">Your description compared with available evidence</caption>
      <thead><tr><th>Feature</th><th>Your description</th><th>Report evidence</th><th>Comparison</th></tr></thead>
      <tbody>{rows.map(row=><tr key={row.concept}>
        <th scope="row">{names[row.concept] ?? row.concept}</th>
        <td data-label="Your description">{row.requested.map((m,i)=><div key={i}>{describe(m)}</div>)}</td>
        <td data-label="Report evidence">{row.observed.length===0?'No mention detected':row.observed.map((m,i)=>
          <div className="observation" key={i}>
            {describe(m)} <button type="button" className="passage-ref" onClick={()=>onOpen(m.evidence_id)}
              aria-label={'View '+m.evidence_id+' for '+row.concept}>{m.evidence_id.split('-').at(-1)} ↗</button>
          </div>)}</td>
        <td className="relation"><span className={'relation-'+row.relation}>{statuses[row.relation]}</span></td>
      </tr>)}</tbody>
    </table>
    <p className="map-note">Automated wording check across {live?'screened excerpts only':'the available passages'}. A shared finding can differ in timing or detail. “Not found” means unknown.</p>
  </div>
}
