'use client';
import Link from 'next/link';
import {createContext,useContext,useState,FormEvent,ReactNode} from 'react';
import {usePathname,useRouter,useSearchParams} from 'next/navigation';
import type {Field,FormSchema,PageData,RecordData} from '@/lib/types';
export const AppContext=createContext<{submit:(event:FormEvent<HTMLFormElement>,url?:string)=>Promise<void>;busy:boolean;session:RecordData}>({submit:async()=>{},busy:false,session:{}});
export const money=(value:unknown)=>Number(value||0).toLocaleString('en-PK',{minimumFractionDigits:2,maximumFractionDigits:2});
export const label=(value:any):string=>value==null?'—':typeof value==='object'?String(value.label||value.name||value.number||'—'):String(value);
export function Badge({value}:{value:string}){return <span className={`badge ${value}`}>{value}</span>}
export function Errors({errors}:{errors?:string[]}){return <>{errors?.map((e,i)=><div className="flash error" role="alert" key={i}>{e}</div>)}</>}
export function AppForm({children,action,className='',confirm}:{children:ReactNode;action?:string;className?:string;confirm?:string}){
 const ctx=useContext(AppContext); return <form className={className} onSubmit={e=>{if(confirm&&!window.confirm(confirm)){e.preventDefault();return;}void ctx.submit(e,action);}}><fieldset disabled={ctx.busy} style={{border:0,padding:0,margin:0,minWidth:0}}>{children}</fieldset></form>;
}
export function FieldInput({field,onChange}:{field:Field;onChange?:React.ChangeEventHandler<HTMLInputElement|HTMLSelectElement|HTMLTextAreaElement>}){
 const id='field-'+field.name; const common={id,name:field.name,required:field.required,disabled:field.disabled,onChange,...field.attrs};
 const value=field.value==null?'':typeof field.value==='object'&&!Array.isArray(field.value)?JSON.stringify(field.value):String(field.value);
 if(field.type==='hidden')return <input type="hidden" name={field.name} value={value}/>;
 let input;
 if(field.type==='checkbox')input=<input {...common} type="checkbox" defaultChecked={!!field.value}/>;
 else if(field.type==='textarea')input=<textarea {...common} defaultValue={value}/>;
 else if(field.type==='select'||field.type==='multiselect')input=<select {...common} multiple={field.type==='multiselect'} defaultValue={field.type==='multiselect'?(Array.isArray(field.value)?field.value.map(String):[]):value}>{field.choices.map((o,i)=><option key={o.value+'-'+i} value={o.value}>{o.label}</option>)}</select>;
 else input=<input {...common} type={field.type} defaultValue={value} autoComplete={field.type==='password'?'new-password':undefined}/>;
 return <label htmlFor={id} className={`field ${field.type==='checkbox'?'field-checkbox':''} ${field.errors.length?'error':''}`}><span>{field.label}{field.required?' *':''}</span>{input}{field.help&&<span className="help">{field.help}</span>}{field.errors.map((e,i)=><span role="alert" className="field-errors" key={i}>{e}</span>)}</label>;
}
export function Fields({schema,exclude=[]}:{schema:FormSchema;exclude?:string[]}){return <><Errors errors={schema.errors}/><div className="form-grid">{schema.fields.filter(f=>!exclude.includes(f.key)).map(f=><FieldInput key={f.name} field={f}/>)}</div></>}
export function FilterForm({children}:{children?:ReactNode}){const router=useRouter(),path=usePathname(),params=useSearchParams();return <form className="toolbar" onSubmit={e=>{e.preventDefault();const q=new URLSearchParams(params.toString());q.delete('page');new FormData(e.currentTarget).forEach((v,k)=>{if(typeof v==='string'){if(v)q.set(k,v);else q.delete(k)}});router.push(path+'?'+q.toString())}}>{children}<button type="submit">Apply filters</button></form>}
export function DateFilters({data}:{data:RecordData}){return <><label>From<input type="date" name="start" defaultValue={data.start}/></label><label>To<input type="date" name="end" defaultValue={data.end}/></label></>}
export function Pagination({page}:{page?:PageData}){const q=useSearchParams(),path=usePathname();if(!page)return null;const url=(n:number)=>{const p=new URLSearchParams(q.toString());p.set('page',String(n));return path+'?'+p.toString()};return <div className="pagination"><span>{page.total} records · Page {page.number} of {page.pages}</span><div className="actions">{page.has_previous&&<Link className="btn" href={url(page.number-1)}>Previous</Link>}{page.has_next&&<Link className="btn" href={url(page.number+1)}>Next</Link>}</div></div>}
export function Table({headers,rows}:{headers:string[];rows:ReactNode[][]}){return <div className="table-wrap"><table><thead><tr>{headers.map((h,i)=><th key={i}>{h}</th>)}</tr></thead><tbody>{rows.length?rows.map((row,i)=><tr key={i}>{row.map((cell,j)=><td key={j}>{cell}</td>)}</tr>):<tr><td className="empty" colSpan={headers.length}>No records found.</td></tr>}</tbody></table></div>}
export function DocumentTable({docs}:{docs:RecordData[]}){return <Table headers={['Document','Date','Partner','Type','Status','Total']} rows={docs.map(d=>[<Link key="link" href={`/documents/${d.id}/`}>{d.number}</Link>,d.date,label(d.party),d.kind_label,<Badge key="badge" value={d.status}/>,money(d.total)])}/>}
export function Metric({name,value,hint}:{name:string;value:ReactNode;hint?:string}){return <div className="metric"><label>{name}</label><strong>{value}</strong>{hint&&<small>{hint}</small>}</div>}
export function Download({href,children}:{href:string;children:ReactNode}){return <a className="btn" href={'/api'+href}>{children}</a>}
export function can(session:RecordData,permission:string){return session.permissions?.includes(permission)}
export function titleCase(value:string){return value.replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase())}
export function GenericForm({data}:{data:RecordData}){return <section className="card"><p className="help">{data.help_text}</p><AppForm><Fields schema={data.form}/><div className="form-actions"><button className="primary" type="submit">Save changes</button>{data.back_url&&<Link className="btn" href={data.back_url}>Cancel</Link>}</div></AppForm></section>}
export function ThemeButton(){const [dark,setDark]=useState(false);return <button type="button" className="icon-button" aria-label="Toggle dark mode" onClick={()=>{document.body.dataset.theme=dark?'light':'dark';setDark(!dark)}}>{dark?'☀':'☾'}</button>}
