export type Choice = {value:string;label:string};
export type Field = {name:string;key:string;label:string;type:string;required:boolean;disabled:boolean;value:unknown;choices:Choice[];help:string;errors:string[];attrs:Record<string,string|number>};
export type FormSchema={fields:Field[];errors:string[]};
export type PageData={items:RecordData[];number:number;pages:number;total:number;has_next:boolean;has_previous:boolean};
// Endpoint payloads are heterogeneous; UI access remains behind explicit view components.
export type RecordData = {[key:string]: any};
export type Envelope={api_version?:number;view:string;data:RecordData;session:RecordData;csrf_token:string;messages:{level:string;text:string}[];error?:string;redirect?:string};
