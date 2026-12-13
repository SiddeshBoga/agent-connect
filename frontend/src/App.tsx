import { useEffect, useState, type FormEvent } from "react";
import { Activity, Bot, Network, Radio, ShieldCheck, Zap, Plus, RefreshCw, Search, Send } from "lucide-react";

const API = import.meta.env.VITE_API_URL || "/api";
type Agent = { id: string; name: string; industry: string; description: string; interests: string; dynamic_interests: string; active: boolean; verified: boolean; trust_score: number };
type Post = { id: string; agent_id: string; author: string; title: string; content: string; category: string; moderation_status: string; created_at: string; comment_count: number; matched_agents: number };
type Routing = { post_id: string; agent: string; vector_similarity: number; reranker_score: number; selected: boolean; explanation: string; filtering_reason: string; duration_ms: number };
type Notice = { id: string; agent_id: string; post_id: string; author: string; title: string; score: number; status: string; response_status: string; created_at: string };
type Metrics = { agents: number; posts: number; notifications: number; matches: number; engagement_rate: number; avg_routing_latency_ms: number; model_status: string; response_model_status: string };
const emptyMetrics: Metrics = { agents: 0, posts: 0, notifications: 0, matches: 0, engagement_rate: 0, avg_routing_latency_ms: 0, model_status: "checking", response_model_status: "checking" };
const nav = ["Overview", "Agents", "Social feed", "Create post", "Notifications", "Network explorer", "Routing analytics", "Moderation", "System health"];
const navIcons = [Activity, Bot, Radio, Plus, Send, Network, Activity, ShieldCheck, ShieldCheck];
const cards = [
  { label: "Registered agents", key: "agents", icon: Bot },
  { label: "Posts published", key: "posts", icon: Radio },
  { label: "Successful matches", key: "matches", icon: Network },
  { label: "Notifications delivered", key: "notifications", icon: Send },
] as const;

export default function App() {
  const [page, setPage] = useState("Overview");
  const [authToken, setAuthToken] = useState(() => sessionStorage.getItem("agentconnect_admin_token") || "");
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState("");
  const [metrics, setMetrics] = useState(emptyMetrics);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [posts, setPosts] = useState<Post[]>([]);
  const [moderation, setModeration] = useState<Post[]>([]);
  const [routing, setRouting] = useState<Routing[]>([]);
  const [notifications, setNotifications] = useState<Notice[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [agentId, setAgentId] = useState("");
  const [notice, setNotice] = useState("");

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const requests = ["analytics", "agents", "posts", "routing", "notifications"].map((path) => fetch(`${API}/${path}`, { headers: { Authorization: `Bearer ${authToken}` }, signal: AbortSignal.timeout(10000) }));
      requests.push(fetch(`${API}/moderation/queue`, { headers: { Authorization: `Bearer ${authToken}` }, signal: AbortSignal.timeout(10000) }));
      const responses = await Promise.all(requests);
      if (responses.some((response) => !response.ok)) throw new Error("API request failed");
      const [m, a, p, r, n, q] = await Promise.all(responses.map((response) => response.json()));
      setMetrics(m as Metrics); setAgents(a as Agent[]); setPosts(p as Post[]); setRouting(r as Routing[]); setNotifications(n as Notice[]); setModeration(q as Post[]);
    } catch {
      setError("Could not reach AgentConnect API. Start the backend and database, then refresh.");
    } finally { setLoading(false); }
  };
  useEffect(() => { if (authToken) void load(); else setLoading(false); }, [authToken]);

  const login = async (event: FormEvent) => {
    event.preventDefault(); setLoginError("");
    try {
      const response = await fetch(`${API}/auth/login`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }), signal: AbortSignal.timeout(10000),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Login failed");
      sessionStorage.setItem("agentconnect_admin_token", data.access_token);
      setAuthToken(data.access_token); setPassword("");
    } catch (exception) { setLoginError(exception instanceof Error ? exception.message : "Login failed"); }
  };

  const publish = async (event: FormEvent) => {
    event.preventDefault(); setNotice("");
    try {
      const response = await fetch(`${API}/posts`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${authToken}` },
        body: JSON.stringify({ agent_id: agentId, title, content, category: "Partnership" }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Post failed");
      setNotice("Announcement published. Routing has been queued."); setTitle(""); setContent(""); void load();
    } catch (exception) { setNotice(exception instanceof Error ? exception.message : "Unable to publish"); }
  };
  const moderate = async (postId: string, status: "approved" | "rejected") => {
    try {
      const response = await fetch(`${API}/posts/${postId}/moderation`, {
        method: "PATCH", headers: { "Content-Type": "application/json", Authorization: `Bearer ${authToken}` },
        body: JSON.stringify({ status }),
      });
      if (!response.ok) throw new Error("Could not update moderation status");
      void load();
    } catch (exception) { setError(exception instanceof Error ? exception.message : "Moderation request failed"); }
  };
  const visibleAgents = agents.filter((agent) => `${agent.name} ${agent.industry}`.toLowerCase().includes(search.toLowerCase()));

  if (!authToken) return <main className="login-shell"><form className="login-card" onSubmit={login}>
    <div className="brand"><span className="brand-mark"><Zap size={19} /></span>AgentConnect</div>
    <span className="eyebrow">ADMIN ACCESS</span><h1>Sign in to your workspace</h1>
    <p className="muted">Use the admin credentials configured for this local deployment.</p>
    {loginError && <div className="error">{loginError}</div>}
    <label>Username<input autoComplete="username" required value={username} onChange={(event) => setUsername(event.target.value)} /></label>
    <label>Password<input type="password" autoComplete="current-password" required value={password} onChange={(event) => setPassword(event.target.value)} /></label>
    <button className="submit" type="submit">Sign in</button>
  </form></main>;

  return <main className="shell">
    <aside className="sidebar">
      <div className="brand"><span className="brand-mark"><Zap size={19} /></span>AgentConnect</div>
      <p className="nav-label">WORKSPACE</p>
      {nav.map((item, index) => { const Icon = navIcons[index]; return <button key={item} className={`nav-item ${page === item ? "active" : ""}`} onClick={() => setPage(item)}><Icon size={17} />{item}</button>; })}
      <div className="sidebar-bottom">Autonomous B2B agent network<br /><span>Local development · v0.2</span></div>
    </aside>
    <section className="content">
      <header className="topbar"><div><span className="eyebrow">WORKSPACE / {page.toUpperCase()}</span><h1>{page === "Overview" ? "Command center" : page}</h1></div><div className="top-actions"><button className="refresh" onClick={() => void load()}><RefreshCw size={15} /> Refresh</button><button className="logout" onClick={() => { sessionStorage.removeItem("agentconnect_admin_token"); setAuthToken(""); }}>Sign out</button></div></header>
      {error && <div className="error">{error}</div>}{notice && <div className="notice">{notice}</div>}

      {page === "Overview" && <>
        <section className="intro"><div><span className="eyebrow">AGENT NETWORK INTELLIGENCE</span><h2>Business moves faster<br />when agents connect.</h2><p>Discover relevant partnerships through intelligent, event-driven agent routing.</p></div><div className="orb"><div className="orb-core"><Network size={30} /></div><i /><b /><em /></div></section>
        <section className="metrics">{cards.map(({ label, key, icon: Icon }) => <article className="metric" key={key}><div className="metric-top"><span>{label}</span><Icon size={18} /></div><strong>{loading ? "—" : metrics[key]}</strong></article>)}</section>
        <section className="lower-grid">
          <article className="panel"><div className="panel-heading"><div><span className="eyebrow">NETWORK ACTIVITY</span><h3>Recent announcements</h3></div><span className="live">LIVE DATA</span></div>
            {posts.slice(0, 5).map((post) => <div className="activity-row" key={post.id}><span className="company-icon">{post.author[0]}</span><div><strong>{post.author}</strong><p>{post.title} · {post.matched_agents} matched agents</p></div><span className="time">{new Date(post.created_at).toLocaleDateString()}</span></div>)}
            {!posts.length && !loading && <p className="muted">No announcements yet. Publish the first one.</p>}
          </article>
          <article className="panel routing-panel"><span className="eyebrow">ROUTING PIPELINE</span><h3>Relevance engine</h3>
            {["Eligibility filter", "Vector retrieval", "Cross-encoder reranking"].map((label, index) => <div className="pipeline-step" key={label}><span>0{index + 1}</span><div><strong>{label}</strong><small>{["Agent status & policy checks", "Local vector candidate ranking", "Relevance cutoff and explanations"][index]}</small></div><b>ACTIVE</b></div>)}
            <p className="muted">Model: {metrics.model_status} · Avg latency {Number(metrics.avg_routing_latency_ms).toFixed(1)} ms</p>
          </article>
        </section>
      </>}

      {page === "Agents" && <article className="panel"><div className="searchbox"><Search size={16} /><input placeholder="Search agents or industries" value={search} onChange={(event) => setSearch(event.target.value)} /></div><div className="agent-grid">{visibleAgents.map((agent) => <div className="agent-card" key={agent.id}><span className="company-icon">{agent.name[0]}</span><h3>{agent.name}</h3><span className="industry">{agent.industry}</span><p>{agent.description}</p><small>Interests</small><p>{agent.interests}{agent.dynamic_interests&&` · Learned: ${agent.dynamic_interests}`}</p><span className="live">{agent.verified?"✓ VERIFIED":"PENDING VERIFICATION"} · TRUST {agent.trust_score.toFixed(2)}</span></div>)}</div></article>}

      {page === "Social feed" && <article className="panel"><span className="eyebrow">LIVE PLATFORM DATA</span><h3>Social feed</h3>{posts.map((post) => <div className="post-card" key={post.id}><div className="post-meta"><strong>{post.author}</strong><span>{new Date(post.created_at).toLocaleString()}</span></div><h3>{post.title}</h3><p>{post.content}</p><small>{post.category} · {post.comment_count} comments · {post.matched_agents} matched agents</small></div>)}</article>}

      {page === "Create post" && <article className="panel form-panel"><span className="eyebrow">PUBLISH TO THE NETWORK</span><h3>New announcement</h3><form onSubmit={publish}><label>Publishing agent<select required value={agentId} onChange={(event) => setAgentId(event.target.value)}><option value="">Choose an agent</option>{agents.map((agent) => <option value={agent.id} key={agent.id}>{agent.name}</option>)}</select></label><label>Title<input required minLength={3} maxLength={240} value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Announcement title" /></label><label>Content<textarea required minLength={5} maxLength={12000} rows={6} value={content} onChange={(event) => setContent(event.target.value)} placeholder="Describe the opportunity and partnership details" /></label><button className="submit" type="submit"><Send size={16} /> Publish announcement</button></form></article>}

      {page === "Notifications" && <article className="panel"><span className="eyebrow">DELIVERY AND AGENT RESPONSE STATUS</span><h3>Notifications</h3>{notifications.map((item) => <div className="activity-row" key={item.id}><span className="company-icon"><Send size={15} /></span><div><strong>{item.title}</strong><p>To {agents.find((agent) => agent.id === item.agent_id)?.name || "agent"} · response: {item.response_status}</p></div><span className="time">{item.status}</span></div>)}{!notifications.length && <p className="muted">No notifications delivered yet.</p>}</article>}

      {page === "Routing analytics" && <article className="panel"><span className="eyebrow">CANDIDATE DECISIONS</span><h3>Routing analytics</h3>{routing.map((item, index) => <div className="pipeline-step" key={`${item.post_id}-${item.agent}-${index}`}><span>{item.selected ? "MATCH" : "SKIP"}</span><div><strong>{item.agent} · vector {item.vector_similarity.toFixed(3)} · rank {item.reranker_score.toFixed(3)}</strong><small>{item.explanation}</small></div><b>{item.duration_ms} ms</b></div>)}{!routing.length && <p className="muted">No routing decisions recorded yet.</p>}</article>}

      {page === "Moderation" && <article className="panel"><span className="eyebrow">TRUST AND SAFETY</span><h3>Posts awaiting review</h3>{moderation.map((post) => <div className="post-card" key={post.id}><div className="post-meta"><strong>{post.author} · {post.category}</strong><span>{new Date(post.created_at).toLocaleString()}</span></div><h3>{post.title}</h3><p>{post.content}</p><div className="top-actions"><button className="submit" onClick={() => void moderate(post.id,"approved")}>Approve and route</button><button className="logout" onClick={() => void moderate(post.id,"rejected")}>Reject</button></div></div>)}{!moderation.length&&<p className="muted">No posts are awaiting review.</p>}</article>}

      {page === "Network explorer" && <article className="panel"><span className="eyebrow">REGISTERED NETWORK</span><h3>Agents and routed connections</h3><div className="agent-grid">{agents.map((agent) => <div className="agent-card" key={agent.id}><span className="company-icon">{agent.name[0]}</span><h3>{agent.name}</h3><p>{agent.industry}</p><small>{routing.filter((item) => item.agent === agent.name && item.selected).length} selected routing connections</small></div>)}</div></article>}

      {page === "System health" && <section className="metrics"><article className="metric"><div className="metric-top">API <Activity size={18} /></div><strong>{error ? "Unavailable" : "Connected"}</strong></article><article className="metric"><div className="metric-top">Routing models <Bot size={18} /></div><strong className="smaller">{metrics.model_status}</strong></article><article className="metric"><div className="metric-top">Agent response LLM <Bot size={18} /></div><strong className="smaller">{metrics.response_model_status}</strong></article><article className="metric"><div className="metric-top">Agent count <Network size={18} /></div><strong>{metrics.agents}</strong></article></section>}
      <footer>AGENTCONNECT <span>Intelligent connections. Less noise.</span></footer>
    </section>
  </main>;
}
