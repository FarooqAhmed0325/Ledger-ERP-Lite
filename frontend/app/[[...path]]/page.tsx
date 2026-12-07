import {Suspense} from 'react';
import Workspace from '@/components/Workspace';
export default function Page() {return <Suspense fallback={<div className="loading">Opening your workspace…</div>}><Workspace/></Suspense>}
