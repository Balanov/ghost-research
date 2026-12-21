#set document(title: "Two rows reverse a Python lookup optimization", keywords: ("Python", "performance", "transfer"))
#let ink = rgb("142c37")
#let dim = rgb("455d66")
#let teal = rgb("006f66")
#let rust = rgb("ad4526")
#let frost = rgb("e9f4f1")
#let pale = rgb("f3f6f6")
#let sans = ("Arial", "DejaVu Sans", "Libertinus Serif")
#let tag(body, color:teal) = text(font:sans, weight:"bold",size:8pt,tracking:0.6pt,fill:color,body)
#let small(body) = text(font:sans, size:8.7pt, fill:dim, body)
#let nav = grid(columns:(auto,1fr,auto),align:horizon,
  tag[GH / 01], align(center,small[ #link(<start>)[01  Finding] #h(12pt) #link(<method>)[02  Methods] #h(12pt) #link(<data>)[03  Results] #h(12pt) #link(<close>)[04  Discussion] ]),tag(color:rust)[DRAFT])
#set page(paper:"a4",margin:(left:20mm,right:20mm,top:22mm,bottom:21mm),header-ascent:35%, footer-descent:40%,
  header:[#nav #v(3pt) #line(length:100%,stroke:0.5pt+rgb("a5c0bc"))],
  footer:context [#line(length:100%, stroke:0.5pt+rgb("bbcccc")) #v(2pt) #grid(columns:(1fr,auto), small[GHOST   /   Transfer study     •     20 December 2026     •     Not peer reviewed],tag(color:dim)[#counter(page).display() / 4])])
#set text(font:"Libertinus Serif",size:11.35pt,fill:ink,lang:"en")
#set par(justify:false, leading:0.66em, spacing:0.95em)
#set heading(numbering:none)
#show heading.where(level:1): it => block(above:0pt,below:10pt)[#set par(leading:0.18em);#text(size:25pt,weight:"bold",it.body)]
#let sub(t) = block(above:15pt,below:7pt,text(font:sans,size:11pt,weight:"bold",fill:teal,t))
#let note(t) = block(above:6pt,below:8pt)[#set par(leading:0.4em);#small(t)]
#let panel(t) = block(fill:frost,width:100%,inset:(x:11pt,y:9pt),stroke:(left:2pt+teal),t)
#let rowtable(cols, cells) = block(above:8pt,below:3pt)[
 #set text(font:sans,size:if cols==5 {8.4pt} else {9pt})
 #set par(leading:0.3em)
 #table(columns:if cols == 5 { (auto,1.42fr,1.04fr,1.14fr,0.75fr) } else { (auto,)+(1fr,)*(cols - 1) },align:(x,y)=>if x==0{left+horizon}else{right+horizon},
 stroke:none, inset:(x:4pt,y:6pt), fill:(x,y)=>if y==0 {ink}else if calc.even(y){pale}else{white},
 ..cells.enumerate().map(((i,c))=>if i < cols {text(fill:white,weight:"bold",c)}else if calc.rem(i,cols)==0{text(weight:"bold",c)}else{c}))]
#tag[PERFORMANCE ENGINEERING    /    RESEARCH NOTE] <start>
#v(5pt)
#block(below:9pt)[#set par(leading:0.35em);#text(size:29pt,weight:"bold")[Two rows reverse a Python \ lookup optimization]]
#panel[#set text(size:10.9pt);#tag[ABSTRACT] #h(3pt) #text("Can a first-match scan safely be replaced with a dictionary on the basis of input sizes? We separate the availability of a rewrite site from the speed of a lookup kernel. A narrow syntax screen of 1,389 files in ten Python distributions found no sites. On ten constructed full-manifest comparisons, indexing reduced median paired lookup time by at least 20% in all ten, but did so in none of the single-probe or repeated-first-probe cases. An exploratory two-row swap reversed the preferred method without changing the query sequence or the output. This is evidence against a size-only choice on these inputs, not evidence of faster packages.")]
#sub("01   /   A matched counterexample")
#text("Make a table of 1,024 ordered rows keyed by four-digit strings from 0000 to 1023. Query 0000 thirty-two times, then 0001 ninety-six times. In the near layout, the second key is in position 2. In the far layout, swap positions 2 and 1,024. Both lookups must return the same original row objects in the same order. The first 32 lookups even take the same scan path.")


#block(above:6pt,below:7pt)[
#set text(font:sans,size:9pt)
#table(columns:(1fr,1fr,1fr,1.25fr,1fr), stroke:none, inset:(x:6pt,y:4pt),align:center,
 fill:(x,y)=>if y==0{pale}else if x==2 or x==4{rgb("f5f1e7")}else{white},
 [*Layout*], [row 1], [row 2], [rows 3–1,023], [row 1,024],
 [Near], [0000], [*0001*], [unchanged], [1023],
 [Far], [0000], [1023], [unchanged], [*0001*])]
#grid(columns:(1fr,1fr),gutter:8pt,
 block(fill:pale,inset:8pt,width:100%)[#tag(color:rust)[NEAR    /    INDEX LOSES] #linebreak() #text(size:17pt,weight:"bold",fill:rust)[5.86× slower] #linebreak() #small[224 rows inspected by scan]],
 block(fill:frost,inset:8pt,width:100%)[#tag[FAR    /    INDEX WINS] #linebreak() #text(size:17pt,weight:"bold",fill:teal)[34.78× faster] #linebreak() #small[98,336 rows inspected by scan]])
#rowtable(5,("Layout","Scan  /  µs","Eager  /  µs","Deferred  /  µs","Eager : scan","Near","7.65 [6.63, 10.07]","41.39 [39.93, 46.41]","15.90 [15.49, 18.13]","5.861","Far","1,527.05 [1 463.50, 1 614.53]","42.76 [40.94, 48.22]","152.18 [143.25, 169.41]","0.02875"))
#note("Table 1. Post hoc control. Median [Q1, Q3] per batch across 31 randomized rounds. Ratios summarize within-round time pairs, not ratios of marginal medians. Source: swap.csv.")

#text("A deterministic rule using only table length and query count must choose the same policy twice. On these measured paired costs, choosing eager incurs a 5.86× penalty in the near case; choosing scan incurs a 34.78× penalty in the far case. The smaller worst-case penalty is 5.86× only for this pair and these two fixed actions. No such bound is claimed for adaptive policies or other machines.")

#text("The scan inspects 32 + 96 × 2 = 224 rows in one layout and 32 + 96 × 1,024 = 98,336 in the other. Indexing visits all 1,024 rows to build the map in either case. Input sizes hide this difference in work.")


#pagebreak()
= What was measured <method>
#sub("Corpus and exposure")
#text("The local protocol fixed two releases of each of ten familiar packages before measurements. This convenience sample is not representative of Python. We checked the SHA-256 of 20 wheel archives against PyPI release metadata. No wheel code was executed. A newer setuptools wheel bundled several dependency manifests. After the first collection stopped, we required exactly one root-level RECORD per archive and repeated collection without replacing packages. The protocol was not publicly registered.")

#text("The abstract syntax tree screen examined every .py member in the newer wheels, including vendored files. A broad match required next with two positional arguments and no keywords, a single synchronous generator clause binding a name, and one equality filter. A narrow match also required loop context, a named collection, returning the row, and a direct row field compared with another name. This detector misses alternate loops, helper calls and some comprehension contexts; even a hit would require binding and mutation analysis. The second count of all next calls was exploratory.")

#sub("Constructed comparisons")
#text("For each wheel pair we extracted the ordered paths in RECORD [1]. Each old path and its ordinal formed one row. Queries were all new paths in order, the first new path once, or that path repeated to match the full query count. For every pair, the first new path equaled the first old path. Single and repeated queries are therefore deliberately favorable to scanning, not estimates of typical usage. The code compares paths, not file content. Two planned controls used 128 queries for the first or last of 1,024 rows. The matched swap in Section 1 was added after these controls.")

#sub("Lookup contract")
#text("Scan stops at the first equal key. Eager builds a new dictionary per batch using setdefault to preserve the first duplicate. Deferred scans until at least four table lengths have been inspected, then indexes for any remaining probes. Its enumeration, slicing and extra output work are charged to it. All use stable lists of string keys and return original rows in query order or None on misses. A generator reference checked object identity on each task before timing and after allocation trials. The test suite also checked 1,000 seeded random inputs and hand-written edge cases. This is testing, not a proof for arbitrary Python.")

#sub("Design and measurement")
#text("On one Windows 11 x86-64 host, CPython 3.13.12 ran one process per experiment. After warm-up, each case and method was calibrated towards 4 ms per block, capped at 50,000 iterations. Each main round shuffled 32 cases and the three methods within each case (seed 20261220). Elapsed perf_counter_ns divided by iteration count gave one batch time. The 15 rounds yielded 1,440 observations. The follow-up shuffled all six layout-method pairs for 31 rounds (seed 20261221; 186 observations). Parsing, input construction and validation were excluded; index building and output allocation were included. Input strings were reused, so cached string hashes may favor indexing.")

#text("Peak traced Python bytes [2] were measured separately, including the output, as the median of three calls; these are neither process RSS nor independent memory samples per round. Paired time ratios were summarized by the median within case, then by the unweighted median across packages where stated. A win was defined as a ratio at most 0.80. Quartiles use inclusive linear interpolation. These are technical repetitions on one machine; no population inference was attempted.")


#pagebreak()
= The gap between speed and coverage <data>
#sub("Applicability comes first")
#text("All 1,389 Python files parsed. An additional traversal counted 290 direct calls spelled next, of which seven used a generator and a default in the specified argument form. Zero met the broad equality filter; zero met the narrow rule. No distributed library was rewritten or timed. The proposed criterion of a 20% end-to-end gain in at least three separate programs was not met. Zero syntax hits do not imply that equivalent operations are absent.")


#sub("Time and allocation trade-offs")
#rowtable(7,("Package","Rows","Queries","Full","Repeated","Single","Peak","babel","1047","1080","0.009","1.285","453.192","4.38","click","22","22","0.258","1.202","9.511","4.07","jinja2","32","31","0.205","1.231","13.298","3.43","pip","524","437","0.020","1.406","219.686","5.19","pygments","327","333","0.027","1.237","133.350","3.37","pytest","80","80","0.093","1.213","32.926","2.86","requests","23","23","0.268","1.261","9.819","4.07","rich","83","83","0.093","1.244","32.840","2.86","setuptools","265","554","0.013","0.809","103.075","2.36","urllib3","33","42","0.138","1.061","13.690","2.59"))
#note("Table 2. Median paired eager / scan wall-time ratios; below 1 favors eager. The last column is the ratio of peak traced bytes for full batches. Values are rounded; thresholds used the underlying ratios. Sources: summary.csv and raw.csv.")

#text("Across the ten full comparisons the median ratio was 0.093. All ten crossed the 0.80 time threshold, while peak traced allocations increased by factors of 2.36–5.19. For repeated-first queries, the median ratio was 1.234, with nine slowdowns and no threshold wins. The remaining case, setuptools, reached 0.809. For a single first query, all ten slowed down (median ratio 32.883). Absolute times matter: a large ratio can reflect a sub-microsecond baseline.")

#text("The deferred strategy crossed the threshold in eight full comparisons but lost to eager in all ten, and to scan in all twenty single or repeated comparisons. In the planned first versus last controls the eager / scan ratio changed from 7.462 to 0.02636. In the follow-up, indexing also raised traced peak bytes from 1,176 to 39,192 in both layouts. These are costs of the implementations measured here, not properties of every possible index.")


#v(6pt)
#panel[#tag[READING EXAMPLE] #linebreak() #text(size:10.8pt)[For Click, a full batch took 0.258 times the scan time with an index. Repeating the first query cost 1.202 times the scan time. Both batches contained 22 queries.]]
#pagebreak()
= What would count as transfer? <close>
#text("The swap is a counterexample to an unconditional rewrite, not a new indexing algorithm. The three implementations were written for the pilot; no model learned a transformation. Work on reusable optimization skills [3] and repository-level evaluation [4] motivates separating three questions: can we find a site, preserve its behavior, and measure a worthwhile application-level gain? The pilot answers none of them affirmatively for an independent program.")

#text("A library of reusable optimization rules should include refusal conditions. Here, a safe recommendation would need evidence about position, key reuse, misses, index lifetime and memory. An early sample can also mislead: the two layouts have identical scan outcomes through probe 32. The deferred method does not establish a general remedy. OS scheduling, hardware, Python version, warm strings and the selected panel limit portability. The measured ratios should not be converted into dollar or energy savings.")

#panel[#text("The next test should freeze a second set of applications and their end-to-end workloads before inspecting results. Include ordinary loops and helpers, test duplicates and mutation, and compare with a maintained human implementation. Count abstentions and regressions. A stronger claim needs an independent rerun, not additional repetitions on this host.")]
#v(8pt)
#sub("Reproduce the evidence")
#block(inset:9pt,fill:pale,width:100%)[#set text(font:"DejaVu Sans Mono",size:9pt);#raw("python test_ghost.py\npython verify.py\npython bench.py rerun\npython swap.py rerun/swap.csv",block:true)]
#note[Run from the repository root with Python 3.13. Use a fresh directory. The core experiment is offline; rechecking PyPI sources is optional.]
#v(6pt)
#sub("References   /   select a title to open its source")
#block(above:7pt,below:7pt)[#set par(leading:0.32em);#grid(columns:(18pt,1fr),tag[01],link("https://packaging.python.org/en/latest/specifications/binary-distribution-format/",text(size:10.1pt,fill:teal,"Python Packaging Authority. Binary distribution format: the .dist-info directory and RECORD.")))]
#block(above:7pt,below:7pt)[#set par(leading:0.32em);#grid(columns:(18pt,1fr),tag[02],link("https://docs.python.org/3/library/tracemalloc.html#tracemalloc.get_traced_memory",text(size:10.1pt,fill:teal,"Python documentation. tracemalloc.get_traced_memory.")))]
#block(above:7pt,below:7pt)[#set par(leading:0.32em);#grid(columns:(18pt,1fr),tag[03],link("https://arxiv.org/abs/2603.27850",text(size:10.1pt,fill:teal,"Zimu Wang et al. Automated Code Efficiency Optimization via Agent Skill Mining. arXiv:2603.27850, 2026.")))]
#block(above:7pt,below:7pt)[#set par(leading:0.32em);#grid(columns:(18pt,1fr),tag[04],link("https://arxiv.org/abs/2511.06090",text(size:10.1pt,fill:teal,"Jeffrey Jian Ma et al. SWE-fficiency: Can Language Models Optimize Real-World Repositories on Real Workloads? arXiv:2511.06090, 2025.")))]
#v(6pt)
#sub("Research record")
#text(size:10.4pt,"Exploratory draft, not submitted or peer reviewed. MiniMax Code (gpt-6.3-astra) assisted with design, code, execution, analysis and drafting. No human authorship, affiliations, funding, conflicts or final approval have been asserted. Human review of methods, sources and declarations is outstanding. Data, scripts, package hashes and the protocol accompany this draft. No inference service is called by the timing experiments.")
