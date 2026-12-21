#let ink=rgb("172e31")
#let teal=rgb("00695c")
#let faint=rgb("e9f3ef")
#let muted=rgb("476263")
#let sans=("Arial","Libertinus Serif")
#let meta(x)=text(font:sans,weight:"bold",fill:teal,size:8.5pt,tracking:0.5pt,x)
#let section(x)=block(above:12pt,below:6pt)[#text(font:sans,weight:"bold",fill:teal,size:11.3pt,x)]
#let title(x)=block(above:12pt,below:12pt)[#set par(leading:0.32em);#text(size:26pt,weight:"bold",x)]
#let callout(x)=block(width:100%,fill:faint,inset:11pt,x)
#let data(n,items)=block(width:100%,above:6pt,below:5pt)[
#set text(font:sans,size:9.2pt)
#table(columns:(auto,)+(1fr,)*(n - 1),inset:(x:6pt,y:5.5pt),stroke:none,align:(x,y)=>if x==0 {left+horizon}else{right+horizon},fill:(x,y)=>if y==0 {ink}else if calc.even(y){faint}else{white},..items.enumerate().map(((i,v))=>if i < n {text(weight:"bold",fill:white,v)}else{v}))]
#let sub(x)=block(below:5pt)[#set par(leading:0.37em);#text(font:sans,size:8.7pt,fill:muted,x)]
#let paper(num,body)={
set page(paper:"a4",margin:(x:19mm,top:22mm,bottom:24mm),header:[#grid(columns:(1fr,auto),meta[GHOST  /  #num    ·    RESEARCH NOTES],meta[20 DEC 2026]) #v(4pt) #line(length:100%,stroke:0.5pt+teal)],footer:[#line(length:100%,stroke:0.5pt+teal) #v(3pt) #sub[Independent project · #link("https://github.com/Balanov")[Maintainer: #text("@Balanov")] · AI-assisted analysis and writing. #linebreak() Unpublished technical note · Not peer reviewed · Research byline not assigned.]])
set text(font:"Libertinus Serif",size:11.7pt,fill:ink,lang:"en")
set par(leading:0.64em,spacing:0.76em)
show link:underline
body
}
