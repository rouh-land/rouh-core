"""The script that carries the Ask AI drawer's questions out through the page around the frame.

`pages_scripts.py` has the other scripts and the messages this one sends and is
sent, and `pages_frames.py` puts it into the page.
"""
from __future__ import annotations

from .pages_scripts import ANSWER_MESSAGE, ASK_MESSAGE, ASK_PREFIX

def ask_script() -> bytes:
    """The Ask AI drawer's questions, carried out through the page around the frame.

    The drawer is the workspace's own code and fetches the laptop proxy's own
    addresses. In Rouh it cannot: the page is sandboxed, so ``connect-src
    'none'`` refuses the request before it leaves the page, and the origin the
    browser gives the page means no sign-in would travel with it anyway. That
    is not a limit to work around - it is what keeps a page that runs its own
    scripts from talking to Rouh as the person.

    So ``fetch`` gets a stand-in, in exactly the same spirit as the storage
    stand-in (``storage_script``): a request to ``/api/...`` is handed to the page that
    frames this one, which is signed in, and comes back a piece at a time. Everything
    else a page fetches is left to the browser and is refused as it always was.

    What comes back is a real ``Response`` over a real stream, so the drawer's
    own reader loop is untouched. What goes up is the path, the method and the
    body, and not the query: the only thing the drawer puts in a query is which
    page it is asking about, and that is the one thing the page around the frame
    decides for itself, from the frame it is showing.
    """
    up = ASK_MESSAGE.encode("ascii")
    down = ANSWER_MESSAGE.encode("ascii")
    prefix = ASK_PREFIX.encode("ascii")
    return (
        b"<script>/* Also put in by Rouh. This page may not call out, so the Ask AI"
        b" drawer on it asks the page that frames it, which is signed in. */\n"
        b"(function(){var p;try{p=window.parent}catch(e){return}"
        b"if(!p||p===window)return;"
        b"var n=0,waiting=Object.create(null),enc=new TextEncoder();"
        b"window.addEventListener('message',function(e){"
        b"if(e.source!==p)return;var m=e.data;"
        b"if(!m||m.type!=='" + down + b"')return;"
        b"var job=waiting[m.id];if(!job)return;"
        b"if(m.part==='open')job.open(m);"
        b"else if(m.part==='chunk')job.chunk(String(m.text||''));"
        b"else if(m.part==='end'){job.end();delete waiting[m.id]}},false);"
        b"var was=window.fetch;"
        b"window.fetch=function(input,init){var here,url;"
        b"try{here=new URL(document.baseURI);"
        b"url=new URL(typeof input==='string'?input:input.url,here)}"
        b"catch(err){return was.apply(window,arguments)}"
        b"if(url.origin!==here.origin||url.pathname.indexOf('" + prefix + b"')!==0)"
        b"return was.apply(window,arguments);"
        b"var id=++n,control=null,opened=false;"
        b"var stream=new ReadableStream({start:function(c){control=c}});"
        b"return new Promise(function(resolve){"
        b"waiting[id]={"
        b"open:function(m){if(opened)return;opened=true;"
        b"resolve(new Response(stream,{status:m.status||500}))},"
        b"chunk:function(t){try{control.enqueue(enc.encode(t))}catch(err){}},"
        b"end:function(){if(!opened){opened=true;resolve(new Response(stream,{status:500}))}"
        b"try{control.close()}catch(err){}}};"
        b"try{p.postMessage({type:'" + up + b"',id:id,path:url.pathname,"
        b"method:String((init&&init.method)||'GET').toUpperCase(),"
        b"body:(init&&typeof init.body==='string')?init.body:''},'*')}"
        b"catch(err){waiting[id].end()}})}"
        b"})();</script>\n"
    )
