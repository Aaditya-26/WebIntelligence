"""Pre-rendered inline SVG diagrams for the in-app Guide (zero external dependencies)."""

SVG_DIAGRAMS: dict[str, str] = {
    'system_layers': """
<svg viewBox="0 0 760 220" role="img" aria-label="System architecture layers">
  <title>System Architecture Layers</title>
  <rect x="20" y="15" width="720" height="42" rx="8" fill="#eef2ff" stroke="#6366f1"/>
  <text x="380" y="41" text-anchor="middle" font-size="14" font-weight="700" fill="#1e1b4b">Presentation Layer: Django Templates + Bootstrap + Chart.js + Guide</text>
  <rect x="20" y="72" width="720" height="42" rx="8" fill="#ecfeff" stroke="#0891b2"/>
  <text x="380" y="98" text-anchor="middle" font-size="14" font-weight="700" fill="#164e63">Web &amp; Security Layer: Auth (@login_required), CSRF, SSRF Guard, Streaming CSV</text>
  <rect x="20" y="129" width="720" height="42" rx="8" fill="#f0fdf4" stroke="#16a34a"/>
  <text x="380" y="154" text-anchor="middle" font-size="12.5" font-weight="700" fill="#14532d">Mining Engines: crawler_engine (BFS), pagerank (NetworkX), usage_mining (Pandas), text_mining (TF-IDF)</text>
  <rect x="20" y="186" width="720" height="28" rx="6" fill="#fefce8" stroke="#ca8a04"/>
  <text x="380" y="204" text-anchor="middle" font-size="12" font-weight="700" fill="#713f12">Storage Layer: MySQL (8 Tables, Composite Indexes, View v_page_intelligence, Proc sp_crawl_summary)</text>
</svg>""",
    'user_journey': """
<svg viewBox="0 0 760 120" role="img" aria-label="User journey from login to dashboard">
  <title>End-to-End User Journey</title>
  <g font-size="12" font-weight="600" text-anchor="middle">
    <rect x="15" y="30" width="120" height="54" rx="8" fill="#eef2ff" stroke="#6366f1"/>
    <text x="75" y="54" fill="#1e1b4b">1. Login</text><text x="75" y="71" font-weight="400" fill="#475569">/accounts/login/</text>
    <line x1="135" y1="57" x2="165" y2="57" stroke="#64748b" stroke-width="2"/>
    <rect x="165" y="30" width="130" height="54" rx="8" fill="#ecfeff" stroke="#0891b2"/>
    <text x="230" y="54" fill="#164e63">2. Register Site</text><text x="230" y="71" font-weight="400" fill="#475569">SSRF validated</text>
    <line x1="295" y1="57" x2="325" y2="57" stroke="#64748b" stroke-width="2"/>
    <rect x="325" y="30" width="130" height="54" rx="8" fill="#f0fdf4" stroke="#16a34a"/>
    <text x="390" y="54" fill="#14532d">3. BFS Crawl</text><text x="390" y="71" font-weight="400" fill="#475569">Pages + Links</text>
    <line x1="455" y1="57" x2="485" y2="57" stroke="#64748b" stroke-width="2"/>
    <rect x="485" y="30" width="125" height="54" rx="8" fill="#faf5ff" stroke="#9333ea"/>
    <text x="547" y="54" fill="#581c87">4. Run Mining</text><text x="547" y="71" font-weight="400" fill="#475569">PR / Usage / TF-IDF</text>
    <line x1="610" y1="57" x2="640" y2="57" stroke="#64748b" stroke-width="2"/>
    <rect x="640" y="30" width="105" height="54" rx="8" fill="#fff7ed" stroke="#ea580c"/>
    <text x="692" y="54" fill="#7c2d12">5. Dashboard</text><text x="692" y="71" font-weight="400" fill="#475569">Findings + CSV</text>
  </g>
</svg>""",
    'crawl_workflow': """
<svg viewBox="0 0 760 150" role="img" aria-label="Crawl workflow with robots, SSRF, redirects, caps, and batch save">
  <title>Polite BFS Crawl Workflow</title>
  <g font-size="11.5" font-weight="600" text-anchor="middle">
    <rect x="10" y="25" width="110" height="50" rx="8" fill="#eef2ff" stroke="#6366f1"/>
    <text x="65" y="47" fill="#1e1b4b">Validate URL</text><text x="65" y="63" font-weight="400" fill="#475569">HTTP/S + Public IP</text>
    <line x1="120" y1="50" x2="145" y2="50" stroke="#64748b" stroke-width="2"/>
    <rect x="145" y="25" width="115" height="50" rx="8" fill="#fef2f2" stroke="#dc2626"/>
    <text x="202" y="47" fill="#7f1d1d">robots.txt</text><text x="202" y="63" font-weight="400" fill="#475569">5xx=block, Delay</text>
    <line x1="260" y1="50" x2="285" y2="50" stroke="#64748b" stroke-width="2"/>
    <rect x="285" y="25" width="120" height="50" rx="8" fill="#ecfeff" stroke="#0891b2"/>
    <text x="345" y="47" fill="#164e63">Fetch + Redirects</text><text x="345" y="63" font-weight="400" fill="#475569">2 MB cap, hop check</text>
    <line x1="405" y1="50" x2="430" y2="50" stroke="#64748b" stroke-width="2"/>
    <rect x="430" y="25" width="130" height="50" rx="8" fill="#f0fdf4" stroke="#16a34a"/>
    <text x="495" y="47" fill="#14532d">Parse + Enqueue</text><text x="495" y="63" font-weight="400" fill="#475569">Links, traps, depth</text>
    <line x1="560" y1="50" x2="585" y2="50" stroke="#64748b" stroke-width="2"/>
    <rect x="585" y="25" width="160" height="50" rx="8" fill="#fefce8" stroke="#ca8a04"/>
    <text x="665" y="47" fill="#713f12">Atomic Batch Save</text><text x="665" y="63" font-weight="400" fill="#475569">WebPage + PageLink</text>
    <text x="380" y="115" font-weight="500" fill="#334155">Deduplicates www/apex hosts, stores SHA-256 url_hash &amp; content_hash, resolves redirect aliases.</text>
  </g>
</svg>""",
    'state_machine': """
<svg viewBox="0 0 760 135" role="img" aria-label="CrawlRun state machine">
  <title>CrawlRun State Machine</title>
  <g font-size="12" font-weight="600" text-anchor="middle">
    <rect x="25" y="35" width="120" height="46" rx="23" fill="#fef3c7" stroke="#d97706"/>
    <text x="85" y="63" fill="#78350f">pending</text>
    <line x1="145" y1="58" x2="215" y2="58" stroke="#475569" stroke-width="2"/>
    <rect x="215" y="35" width="130" height="46" rx="23" fill="#dbeafe" stroke="#2563eb"/>
    <text x="280" y="63" fill="#1e3a8a">running</text>
    <line x1="345" y1="48" x2="465" y2="30" stroke="#16a34a" stroke-width="2"/>
    <rect x="465" y="10" width="145" height="42" rx="21" fill="#dcfce7" stroke="#16a34a"/>
    <text x="537" y="36" fill="#14532d">completed</text>
    <line x1="345" y1="68" x2="465" y2="86" stroke="#dc2626" stroke-width="2"/>
    <rect x="465" y="66" width="265" height="42" rx="21" fill="#fee2e2" stroke="#dc2626"/>
    <text x="597" y="92" fill="#7f1d1d">failed (error or stale &gt; {stale_minutes}m)</text>
  </g>
</svg>""",
    'pagerank_4node': """
<svg viewBox="0 0 760 170" role="img" aria-label="PageRank 4-node worked example">
  <title>PageRank 4-Node Worked Example (d = 0.85)</title>
  <g font-size="12" text-anchor="middle">
    <circle cx="95" cy="50" r="28" fill="#eef2ff" stroke="#4f46e5" stroke-width="2"/>
    <text x="95" y="48" font-weight="700" fill="#1e1b4b">A</text><text x="95" y="63" font-size="10" fill="#4338ca">PR=0.388</text>
    <circle cx="245" cy="50" r="28" fill="#ecfeff" stroke="#0891b2" stroke-width="2"/>
    <text x="245" y="48" font-weight="700" fill="#164e63">B</text><text x="245" y="63" font-size="10" fill="#0e7490">PR=0.202</text>
    <circle cx="245" cy="130" r="28" fill="#f0fdf4" stroke="#16a34a" stroke-width="2"/>
    <text x="245" y="128" font-weight="700" fill="#14532d">C</text><text x="245" y="143" font-size="10" fill="#15803d">PR=0.202</text>
    <circle cx="95" cy="130" r="28" fill="#fff7ed" stroke="#ea580c" stroke-width="2"/>
    <text x="95" y="128" font-weight="700" fill="#7c2d12">D</text><text x="95" y="143" font-size="10" fill="#c2410c">PR=0.208</text>
    <line x1="123" y1="50" x2="215" y2="50" stroke="#64748b" stroke-width="1.8"/>
    <line x1="117" y1="68" x2="220" y2="115" stroke="#64748b" stroke-width="1.8"/>
    <line x1="245" y1="78" x2="245" y2="100" stroke="#64748b" stroke-width="1.8"/>
    <line x1="217" y1="130" x2="125" y2="130" stroke="#64748b" stroke-width="1.8"/>
    <line x1="95" y1="102" x2="95" y2="80" stroke="#64748b" stroke-width="1.8"/>
    <text x="530" y="45" font-weight="700" fill="#0f172a">Formula: PR(u) = (1-d)/N + d * Sum(PR(v)/L(v))</text>
    <text x="530" y="72" fill="#334155">1. Build directed graph from internal page_links</text>
    <text x="530" y="96" fill="#334155">2. Distribute dangling node rank evenly</text>
    <text x="530" y="120" fill="#334155">3. Iterate until L1 delta &lt; 1e-8 (d = 0.85)</text>
    <text x="530" y="144" fill="#334155">4. Cross-check against NetworkX pagerank()</text>
  </g>
</svg>""",
    'session_timeline': """
<svg viewBox="0 0 760 120" role="img" aria-label="Sessionization 30-minute timeout rule">
  <title>Clickstream Sessionization Timeline (30-minute Inactivity Rule)</title>
  <line x1="40" y1="60" x2="720" y2="60" stroke="#94a3b8" stroke-width="2"/>
  <circle cx="90" cy="60" r="8" fill="#2563eb"/><text x="90" y="40" text-anchor="middle" font-size="11" fill="#1e293b">10:00 /</text>
  <circle cx="200" cy="60" r="8" fill="#2563eb"/><text x="200" y="40" text-anchor="middle" font-size="11" fill="#1e293b">10:03 /courses/</text>
  <rect x="70" y="74" width="150" height="24" rx="5" fill="#dbeafe"/><text x="145" y="90" text-anchor="middle" font-size="11" font-weight="600" fill="#1e40af">Session 1 (3m gap)</text>
  <text x="360" y="45" text-anchor="middle" font-size="11" font-weight="700" fill="#dc2626">Gap = 47m &gt; 30m timeout</text>
  <circle cx="530" cy="60" r="8" fill="#16a34a"/><text x="530" y="40" text-anchor="middle" font-size="11" fill="#1e293b">10:50 /contact/</text>
  <rect x="465" y="74" width="130" height="24" rx="5" fill="#dcfce7"/><text x="530" y="90" text-anchor="middle" font-size="11" font-weight="600" fill="#166534">Session 2 (Bounce)</text>
</svg>""",
    'text_pipeline': """
<svg viewBox="0 0 760 120" role="img" aria-label="Text mining TF-IDF pipeline">
  <title>Text Mining Pipeline</title>
  <g font-size="11.5" font-weight="600" text-anchor="middle">
    <rect x="15" y="30" width="125" height="54" rx="8" fill="#eef2ff" stroke="#6366f1"/>
    <text x="77" y="54" fill="#1e1b4b">1. Strip HTML</text><text x="77" y="70" font-weight="400" fill="#475569">nav, footer, aside</text>
    <line x1="140" y1="57" x2="165" y2="57" stroke="#64748b" stroke-width="2"/>
    <rect x="165" y="30" width="135" height="54" rx="8" fill="#ecfeff" stroke="#0891b2"/>
    <text x="232" y="54" fill="#164e63">2. Deduplicate SPA</text><text x="232" y="70" font-weight="400" fill="#475569">by content_hash</text>
    <line x1="300" y1="57" x2="325" y2="57" stroke="#64748b" stroke-width="2"/>
    <rect x="325" y="30" width="135" height="54" rx="8" fill="#f0fdf4" stroke="#16a34a"/>
    <text x="392" y="54" fill="#14532d">3. Tokenize</text><text x="392" y="70" font-weight="400" fill="#475569">NLTK stopwords</text>
    <line x1="460" y1="57" x2="485" y2="57" stroke="#64748b" stroke-width="2"/>
    <rect x="485" y="30" width="125" height="54" rx="8" fill="#faf5ff" stroke="#9333ea"/>
    <text x="547" y="54" fill="#581c87">4. TF-IDF</text><text x="547" y="70" font-weight="400" fill="#475569">max_df fallback</text>
    <line x1="610" y1="57" x2="635" y2="57" stroke="#64748b" stroke-width="2"/>
    <rect x="635" y="30" width="110" height="54" rx="8" fill="#fff7ed" stroke="#ea580c"/>
    <text x="690" y="54" fill="#7c2d12">5. Topic Groups</text><text x="690" y="70" font-weight="400" fill="#475569">Top 25 + Other</text>
  </g>
</svg>""",
    'er_diagram': """
<svg viewBox="0 0 760 190" role="img" aria-label="Database Entity-Relationship diagram">
  <title>MySQL Schema Entity-Relationship Diagram</title>
  <g font-size="11.5" font-weight="600" text-anchor="middle">
    <rect x="20" y="20" width="145" height="44" rx="6" fill="#eef2ff" stroke="#4f46e5"/>
    <text x="92" y="46" fill="#1e1b4b">websites_website</text>
    <line x1="165" y1="42" x2="215" y2="42" stroke="#475569" stroke-width="2"/>
    <rect x="215" y="20" width="150" height="44" rx="6" fill="#ecfeff" stroke="#0891b2"/>
    <text x="290" y="46" fill="#164e63">websites_crawlrun</text>
    <line x1="365" y1="42" x2="420" y2="42" stroke="#475569" stroke-width="2"/>
    <rect x="420" y="20" width="130" height="44" rx="6" fill="#f0fdf4" stroke="#16a34a"/>
    <text x="485" y="46" fill="#14532d">web_pages</text>
    <line x1="550" y1="42" x2="600" y2="42" stroke="#475569" stroke-width="2"/>
    <rect x="600" y="20" width="140" height="44" rx="6" fill="#fefce8" stroke="#ca8a04"/>
    <text x="670" y="46" fill="#713f12">page_links</text>
    <rect x="190" y="115" width="155" height="44" rx="6" fill="#faf5ff" stroke="#9333ea"/>
    <text x="267" y="141" fill="#581c87">pagerank_results</text>
    <rect x="375" y="115" width="155" height="44" rx="6" fill="#fff7ed" stroke="#ea580c"/>
    <text x="452" y="141" fill="#7c2d12">usage_sessions / events</text>
    <rect x="560" y="115" width="165" height="44" rx="6" fill="#fdf2f8" stroke="#db2777"/>
    <text x="642" y="141" fill="#831843">text_mining_results</text>
    <line x1="290" y1="64" x2="267" y2="115" stroke="#94a3b8" stroke-width="1.5"/>
    <line x1="290" y1="64" x2="452" y2="115" stroke="#94a3b8" stroke-width="1.5"/>
    <line x1="485" y1="64" x2="642" y2="115" stroke="#94a3b8" stroke-width="1.5"/>
  </g>
</svg>""",
    'dashboard_feed': """
<svg viewBox="0 0 760 150" role="img" aria-label="How modules feed the unified dashboard">
  <title>How Modules Feed the Unified Dashboard</title>
  <g font-size="12" font-weight="600" text-anchor="middle">
    <rect x="30" y="15" width="190" height="36" rx="6" fill="#eef2ff" stroke="#4f46e5"/><text x="125" y="38" fill="#1e1b4b">PageRank (Structural)</text>
    <rect x="30" y="60" width="190" height="36" rx="6" fill="#f0fdf4" stroke="#16a34a"/><text x="125" y="83" fill="#14532d">Usage Mining (Popular)</text>
    <rect x="30" y="105" width="190" height="36" rx="6" fill="#faf5ff" stroke="#9333ea"/><text x="125" y="128" fill="#581c87">Text Mining (Distinctive)</text>
    <line x1="220" y1="33" x2="330" y2="75" stroke="#64748b" stroke-width="2"/>
    <line x1="220" y1="78" x2="330" y2="78" stroke="#64748b" stroke-width="2"/>
    <line x1="220" y1="123" x2="330" y2="81" stroke="#64748b" stroke-width="2"/>
    <rect x="330" y="42" width="195" height="68" rx="8" fill="#ecfeff" stroke="#0891b2"/>
    <text x="427" y="68" fill="#164e63">Integrated Findings</text><text x="427" y="88" font-weight="400" fill="#334155">Spearman Rank r</text>
    <line x1="525" y1="76" x2="565" y2="76" stroke="#64748b" stroke-width="2"/>
    <rect x="565" y="42" width="165" height="68" rx="8" fill="#fff7ed" stroke="#ea580c"/>
    <text x="647" y="68" fill="#7c2d12">Paginated Matrix</text><text x="647" y="88" font-weight="400" fill="#334155">+ ADBMS SQL Tabs</text>
  </g>
</svg>""",
    'request_lifecycle': """
<svg viewBox="0 0 760 120" role="img" aria-label="Django request lifecycle">
  <title>Django Request Lifecycle</title>
  <g font-size="11.5" font-weight="600" text-anchor="middle">
    <rect x="15" y="30" width="110" height="52" rx="8" fill="#f1f5f9" stroke="#64748b"/><text x="70" y="60" fill="#0f172a">HTTP Request</text>
    <line x1="125" y1="56" x2="155" y2="56" stroke="#64748b" stroke-width="2"/>
    <rect x="155" y="30" width="135" height="52" rx="8" fill="#fef2f2" stroke="#dc2626"/><text x="222" y="53" fill="#7f1d1d">Middleware</text><text x="222" y="69" font-weight="400" fill="#475569">Session, CSRF, Auth</text>
    <line x1="290" y1="56" x2="320" y2="56" stroke="#64748b" stroke-width="2"/>
    <rect x="320" y="30" width="125" height="52" rx="8" fill="#eef2ff" stroke="#4f46e5"/><text x="382" y="53" fill="#1e1b4b">URL Router</text><text x="382" y="69" font-weight="400" fill="#475569">config/urls.py</text>
    <line x1="445" y1="56" x2="475" y2="56" stroke="#64748b" stroke-width="2"/>
    <rect x="475" y="30" width="130" height="52" rx="8" fill="#f0fdf4" stroke="#16a34a"/><text x="540" y="53" fill="#14532d">View + ORM/SQL</text><text x="540" y="69" font-weight="400" fill="#475569">Paginated Query</text>
    <line x1="605" y1="56" x2="635" y2="56" stroke="#64748b" stroke-width="2"/>
    <rect x="635" y="30" width="110" height="52" rx="8" fill="#fff7ed" stroke="#ea580c"/><text x="690" y="53" fill="#7c2d12">Template / CSV</text><text x="690" y="69" font-weight="400" fill="#475569">Escaped HTML</text>
  </g>
</svg>""",
}


def get_diagrams(limits: dict) -> dict[str, str]:
    """Return SVG diagrams with live limit values substituted."""
    diagrams = dict(SVG_DIAGRAMS)
    stale_minutes = int(limits.get('crawl_stale_minutes', 30))
    diagrams['state_machine'] = diagrams['state_machine'].replace(
        '{stale_minutes}',
        str(stale_minutes),
    )
    return diagrams
