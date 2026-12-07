'use client';
export default function ErrorPage({reset}: {reset:()=>void}) {return <main className="loading"><h1>Something went wrong</h1><p>Your saved records are unchanged.</p><button onClick={reset}>Try again</button></main>}
