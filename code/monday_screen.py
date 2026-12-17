"""Part 5: the Monday screen. Builds monday_screen.html (self-contained, no server needed)
from the outputs of the other scripts and opens it in the default browser.

    python3 code/monday_screen.py            # build + open
    python3 code/monday_screen.py --no-open  # build only
"""
import json
import sys
import webbrowser
import numpy as np
import pandas as pd
from common import *


def build():
    bets = load("bets")
    bv = pd.read_csv(f"{OUT}/bets_valued.csv")
    pv = pd.read_csv(f"{OUT}/props_valued.csv")
    sv = pd.read_csv(f"{OUT}/sgp_valued.csv")
    bad = pd.read_csv(f"{OUT}/bad_bets_detail.csv")
    acc = pd.read_csv(f"{OUT}/accounts_evidence.csv")
    stats = pd.read_csv(f"{OUT}/account_stats.csv").set_index("account_id")
    quotes = pd.read_csv(f"{OUT}/quotes_detail.csv")
    extras = json.load(open(f"{OUT}/extras.json"))
    fair = pd.read_csv(f"{ANS}/fair_lines.csv")
    sched = load("schedule").set_index("game_id")
    res = load("results").set_index("game_id")

    core = bv[(bv.phase == "pre") & bv.market.isin(["ml", "spread", "total"])]
    exp_pnl = float((-core.ev_time * core.stake).sum() + (-pv.ev * pv.stake).sum() + (-sv.ev * sv.stake).sum())

    def grp(c):
        for k, v in [("lagging BOOK_C", "Lagging BOOK_C in our average"),
                     ("noisy BOOK_B", "Noisy BOOK_B in our average"),
                     ("stale price after news", "Game line stale after OUT news"),
                     ("stale prop after news", "Prop stale after teammate OUT"),
                     ("bad feed tick", "Bad tick: BOOK_B g09 sides swapped"),
                     ("live bet", "Live bet before score hit feed"),
                     ("SGP", "SGP priced as independent legs"),
                     ("mispriced prop", "Prop line = season mean, -115")]:
            if c.startswith(k):
                return v
        return c
    bad["group"] = bad.cause.map(grp)
    bad["edge_usd"] = (bad.edge * bad.stake).fillna(0)
    causes = bad.groupby("group").agg(n=("bet_id", "size"), stake=("stake", "sum"), pnl=("book_pnl", "sum"),
                                      edge=("edge_usd", "sum"), accounts=("account_id", "nunique")).reset_index()
    causes = causes.sort_values("pnl").round(0)

    # per-game: pnl, our-vs-fair gap
    op = load("our_prices"); op = op[op.phase == "pre"].copy()
    op["p"] = novig(op.ml_home, op.ml_away)
    tl = pd.read_csv(f"{OUT}/fair_timeline.csv"); tl["ts"] = pd.to_datetime(tl.ts, utc=True, format="ISO8601")
    m = pd.merge_asof(op.sort_values("ts"), tl.sort_values("ts"), on="ts", by="game_id")
    m["gap_pp"] = (m.p - m.p_home) * 100
    series = {}
    games = []
    news = load("news")
    for g in [f"g{i:02d}" for i in range(1, 19)]:
        d = m[m.game_id == g].dropna(subset=["p_home"])
        step = max(1, len(d) // 300)
        d2 = d.iloc[::step]
        series[g] = {"t": [int(x.value // 10**6) for x in d2.ts], "ours": d2.p.round(4).tolist(),
                     "fair": d2.p_home.round(4).tolist(),
                     "news": [{"t": int(n.ts.value // 10**6), "h": n.player} for n in news[news.game_id == g].itertuples()
                              if "OUT" in n.headline],
                     "bets": [{"t": int(pd.Timestamp(b.ts).value // 10**6), "acct": b.account_id, "cause": b.cause,
                               "stake": b.stake} for b in bad[(bad.game_id == g)].itertuples()
                              if b.cause.startswith(("stale", "bad feed", "noisy"))]}
        gb = bets[bets.game_id == g]
        r = res.loc[g]
        fr = fair[fair.game_id == g].iloc[0]
        games.append({"game": g, "match": f"{sched.loc[g, 'away']} @ {sched.loc[g, 'home']}",
                      "score": f"{r.away_score}-{r.home_score}", "pnl": round(float(gb.book_pnl.sum())),
                      "handle": round(float(gb.stake.sum())), "fair_p": float(fr.home_win_prob),
                      "fair_spread": float(fr.fair_spread), "fair_total": float(fr.fair_total),
                      "max_gap": round(float(d.gap_pp.abs().max()), 1),
                      "mins_off": round(float(((d.gap_pp.abs() > 3) * d.ts.diff().dt.total_seconds().fillna(0)).sum() / 60)),
                      "bad_n": int((bad.game_id == g).sum())})

    acc = acc.join(stats[["w_pnl", "w_stake", "h_clv", "h_n", "signup_date"]], on="account_id")
    acc = acc.sort_values(["action", "w_stake"], ascending=[True, False])
    acc_rows = [{"id": r.account_id, "action": r.action, "group": r.group_id, "evidence": r.evidence,
                 "w_pnl": round(float(-r.w_pnl)) if pd.notna(r.w_pnl) else None,  # customer view
                 "w_stake": round(float(r.w_stake)) if pd.notna(r.w_stake) else 0,
                 "clv": None if pd.isna(r.h_clv) else round(float(r.h_clv) * 100, 1),
                 "signup": r.signup_date} for r in acc.itertuples()]

    q = quotes.copy()
    q_rows = [{"id": r.request_id, "acct": r.account_id, "price": None if pd.isna(r.price) else int(r.price),
               "stake": float(r.max_stake), "p": r.p_fair, "note": r.note} for r in q.itertuples()]

    ev = json.load(open(f"{OUT}/evidence.json"))
    eb = ev["books"]
    reg = eb["future_price_regression"]
    timing = {"BOOK_A": f"leads (A's price an hour ahead = {reg['BOOK_A']['BOOK_A']:.0%} A)",
              "BOOK_B": f"moves with A ({reg['BOOK_B']['BOOK_A']:.0%} of its future is A)",
              "BOOK_C": f"trails A by ~{eb['C_lag_minutes_best_fit']} min; froze 24 min after Jessup news"}
    books = [{"book": bk, "ticks": eb[bk]["ticks"], "vig": eb[bk]["vig_pct"], "timing": timing[bk],
              "noise": f"{eb[bk]['noise_vs_A']}x A ({eb[bk]['tick_noise_logit']})" if bk != "BOOK_A"
              else f"lowest ({eb[bk]['tick_noise_logit']} logit)",
              "our_w": f"{ev['our_price']['weights'][bk]:.0%}", "fair_w": f"{int(BOOK_W[bk] * 100)}%"}
             for bk in ["BOOK_A", "BOOK_B", "BOOK_C"]]

    data = {
        "kpi": {"pnl": round(float(bets.book_pnl.sum())), "bets": int(len(bets)), "handle": round(float(bets.stake.sum())),
                "games": 18, "exp": round(exp_pnl), "bad_n": int(len(bad)), "bad_pnl": round(float(bad.book_pnl.sum())),
                "bad_edge": round(float(bad.edge_usd.sum())),
                "limit_n": int((acc.action == "limit").sum()), "more_n": int((acc.action == "more_room").sum()),
                "g04": round(float(bets[bets.game_id == "g04"].book_pnl.sum())),
                "a6603": round(float(bets[bets.account_id == "acct_6603"].book_pnl.sum()))},
        "causes": causes.to_dict("records"), "games": games, "series": series, "accounts": acc_rows,
        "quotes": q_rows, "extras": extras, "books": books,
    }
    html = TEMPLATE.replace("/*DATA*/", json.dumps(data, default=float))
    path = os.path.join(ROOT, "monday_screen.html")
    open(path, "w").write(html)
    return path


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Monday screen - weekend of Nov 20-23</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
.viz-root{color-scheme:light;--surface-0:#f6f6f4;--surface-1:#ffffff;--text-primary:#191919;--text-secondary:#666666;
 --grid:#e6e6e6;--line:#d0d0d0;--series-1:#257de0;--series-2:#f47230;--neutral:#a3a3a3;--critical:#d03b3b;--good:#008a17;--warn:#b26b00}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;--surface-0:#111;--surface-1:#191919;
 --text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#2c2c2c;--line:#3a3a3a;--series-1:#338ced;--series-2:#e76624;--neutral:#6b6b6b;--critical:#eb6263;--good:#0aac23;--warn:#d28e05}}
*{box-sizing:border-box}body{margin:0}
.viz-root{font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;background:var(--surface-0);color:var(--text-primary);padding:24px 28px 60px;min-height:100vh}
h1{font-size:22px;margin:0}h2{font-size:15px;margin:0 0 10px;font-weight:650}.sub{color:var(--text-secondary);font-size:13px}
.grid{display:grid;gap:16px}.kpis{grid-template-columns:repeat(5,1fr);margin:18px 0}
.card{background:var(--surface-1);border:1px solid var(--line);border-radius:10px;padding:16px 18px}
.kpi .v{font-size:26px;font-weight:700;font-variant-numeric:tabular-nums;margin-top:2px}.kpi .l{color:var(--text-secondary);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.kpi .n{color:var(--text-secondary);font-size:12px;margin-top:4px}
.fixes{grid-template-columns:repeat(3,1fr);margin-bottom:16px}.fix b{display:block;margin-bottom:4px}.fix .num{color:var(--text-secondary);font-size:12px}
.two{grid-template-columns:1.1fr 1fr}
table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
th{text-align:left;font-weight:600;color:var(--text-secondary);font-size:12px;border-bottom:1px solid var(--line);padding:6px 8px}
td{padding:6px 8px;border-bottom:1px solid var(--grid);vertical-align:top}td.r,th.r{text-align:right}
.tag{display:inline-block;font-size:11px;padding:1px 7px;border-radius:9px;border:1px solid var(--line);white-space:nowrap}
.tag.limit::before{content:"\26D4  ";}.tag.more_room::before{content:"\2B06  ";}
.neg{color:var(--critical)}.pos{color:var(--good)}
.scroll{max-height:420px;overflow:auto}
select,input{font:inherit;padding:4px 8px;border:1px solid var(--line);border-radius:6px;background:var(--surface-1);color:var(--text-primary)}
.filters{display:flex;gap:10px;align-items:center;margin-bottom:10px;flex-wrap:wrap}
svg text{fill:var(--text-secondary);font-size:11px}.tip{position:fixed;pointer-events:none;background:var(--surface-1);border:1px solid var(--line);
 border-radius:8px;padding:8px 10px;font-size:12px;box-shadow:0 4px 14px rgba(0,0,0,.12);display:none;max-width:320px;z-index:9}
.legend{display:flex;gap:16px;font-size:12px;color:var(--text-secondary);margin:4px 0 6px}.sw{display:inline-block;width:14px;height:3px;border-radius:2px;vertical-align:middle;margin-right:6px}
.mt{margin-top:16px}.small{font-size:12px;color:var(--text-secondary)}
</style></head>
<body><div class="viz-root">
<div style="display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap">
 <div><h1>Monday screen &mdash; weekend of Fri 20 to Sun 22 Nov</h1>
 <div class="sub">18 games settled &middot; as of Mon 23 Nov 14:00 UTC &middot; book P&amp;L is from our side (negative = we lost)</div></div>
 <div class="sub">Rebuild: <code>python3 code/run_all.py</code></div>
</div>

<div class="grid kpis" id="kpis"></div>

<h2>Fix these first</h2>
<div class="grid fixes">
 <div class="card fix"><b>1. Stop pricing off an equal-weight average of the three books</b>
 Our price is a plain 1/3-each average of A, B and C. BOOK_C trails A by 15&ndash;30 min and froze for 24 min after the Jessup news.
 Weight A ~90%, B ~10%, drop C, and reject ticks that flip sides (BOOK_B g09).<div class="num" id="fix1"></div></div>
 <div class="card fix"><b>2. Move on news and on one-way sharp size</b>
 Our price ignores liability (regression coefficient on net handle: 0). acct_6603 bet $2,500 into the same stale TUL price 23 times in 7 hours.
 Auto-move after max bets from limited accounts; suspend game + props on OUT news until re-priced.<div class="num" id="fix2"></div></div>
 <div class="card fix"><b>3. Close the live, SGP and prop leaks</b>
 Courtsiders bet 2&ndash;7 s before a score reached our feed: add a <span id="delay"></span> s in-play delay.
 SGPs are priced as product of legs &times; 0.90; star-points + team win/over legs are ~1.2&ndash;1.7&times; likelier together. Props never move after the open.<div class="num" id="fix3"></div></div>
</div>

<div class="grid two">
 <div class="card"><h2>Where the money went: bets we should not have taken</h2>
  <div class="small" style="margin-bottom:8px">Book P&amp;L on flagged bets, by cause. Edge given away = bettor's expected value at the time, vs our fair price.</div>
  <div id="causeChart"></div>
  <details class="mt"><summary class="small">Table view</summary><table id="causeTbl"></table></details>
 </div>
 <div class="card"><h2>Our moneyline vs fair, per game</h2>
  <div class="filters"><label class="small">Game <select id="gameSel"></select></label><span class="small" id="gameInfo"></span></div>
  <div class="legend"><span><span class="sw" style="background:var(--series-1)"></span>Fair home win prob (A 90% / B 10%)</span>
   <span><span class="sw" style="background:var(--series-2)"></span>Our offered home win prob</span>
   <span><span class="sw" style="background:var(--text-primary);height:8px;width:8px;border-radius:50%"></span>Flagged bet</span></div>
  <div id="priceChart"></div>
 </div>
</div>

<div class="card mt"><h2>Games</h2>
 <div class="small" style="margin-bottom:6px">Minutes off = time our offered price was more than 3 points from fair. Sorted by book P&amp;L.</div>
 <div class="scroll" style="max-height:none"><table id="gameTbl"></table></div></div>

<div class="card mt"><h2>Accounts to change</h2>
  <div class="filters"><select id="accFilter"><option value="">All changes</option><option value="limit">Limit</option><option value="more_room">More room</option></select>
   <input id="accSearch" placeholder="Search account or group"></div>
  <div class="scroll"><table id="accTbl"></table></div>
  <div class="small mt">Sharp vs lucky: CLV against our close over the season (recs average about &minus;6%). Weekend results are noise; acct_7028 won $55k from us this weekend with &minus;8.4% CLV over 77 bets: a recreational player running hot, so more room, not a limit.</div>
</div>
<div class="grid two mt">
 <div class="card"><h2>Feed health</h2><table id="bookTbl"></table>
  <div class="small mt">Thrown away: BOOK_B ticks 4077/4080/4082 (g09, 18:48&ndash;18:50 UTC), with the home and away moneylines swapped (home &minus;310 with home +10.5). Our book picked them up and showed KNX +123 when fair was +240.</div></div>
 <div class="card"><h2>In-play delay</h2><table id="delayTbl"></table>
  <div class="small mt">A delay holds a live bet for N seconds and re-quotes it if a score reaches our feed in that window.</div></div>
</div>

<div class="card mt"><h2>Next weekend: quotes out</h2>
 <div class="small" id="riskLine" style="margin-bottom:8px"></div>
 <div class="filters"><input id="qSearch" placeholder="Search request or account"></div>
 <div class="scroll"><table id="qTbl"></table></div>
</div>
<div class="tip" id="tip"></div>
</div>
<script>
const D=/*DATA*/;
const $=s=>document.querySelector(s), fmt=n=>n==null?'':(n<0?'\u2212$':'$')+Math.abs(Math.round(n)).toLocaleString();
const pct=x=>(x*100).toFixed(1)+'%', tip=$('#tip');
function showTip(e,h){tip.innerHTML=h;tip.style.display='block';const x=Math.min(e.clientX+14,innerWidth-330);tip.style.left=x+'px';tip.style.top=(e.clientY+14)+'px'}
function hideTip(){tip.style.display='none'}
const K=D.kpi;
$('#kpis').innerHTML=[
 ['Weekend book P&L',fmt(K.pnl),`${K.bets.toLocaleString()} bets &middot; ${fmt(K.handle)} handle`],
 ['Expected P&L at fair',fmt(K.exp),'what this book of bets was worth at fair prices: the edge was given away up front, the rest is variance'],
 ['Flagged bad bets',K.bad_n,`${fmt(K.bad_pnl)} realised &middot; ${fmt(K.bad_edge)} edge given away`],
 ['g04 TUL v DSM',fmt(K.g04),`acct_6603, all games: ${fmt(K.a6603)}`],
 ['Account changes',`${K.limit_n} / ${K.more_n}`,'limit / more room &middot; 3 linked groups']
].map(([l,v,n])=>`<div class="card kpi"><div class="l">${l}</div><div class="v ${String(v).startsWith('\u2212')?'neg':''}">${v}</div><div class="n">${n}</div></div>`).join('');
const cs=D.causes;
$('#fix1').textContent=`Stale-C + noisy-B bets: ${fmt(cs.filter(c=>c.group.includes('BOOK')).reduce((a,c)=>a+c.pnl,0))} book P&L`;
$('#fix2').textContent=`News-stale lines + props: ${fmt(cs.filter(c=>c.group.toLowerCase().includes('news')||c.group.includes('teammate')).reduce((a,c)=>a+c.pnl,0))}`;
$('#delay').textContent=D.extras.live_delay.recommended_delay_s;
$('#fix3').textContent=`Live, SGP and prop flags: ${cs.filter(c=>/Live|SGP|Prop/.test(c.group)).reduce((a,c)=>a+c.n,0)} bets`;

// cause bars (single series: book P&L, diverging from zero)
(function(){const W=560,rowH=30,H=cs.length*rowH+24,L=215,R=70;const mn=Math.min(0,...cs.map(c=>c.pnl)),mx=Math.max(0,...cs.map(c=>c.pnl));
 const x=v=>L+(v-mn)/(mx-mn)*(W-L-R);let s=`<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Book P&L by cause">`;
 s+=`<line x1="${x(0)}" x2="${x(0)}" y1="0" y2="${H-18}" stroke="var(--line)"/>`;
 cs.forEach((c,i)=>{const y=i*rowH+4,x0=x(Math.min(0,c.pnl)),w=Math.max(2,Math.abs(x(c.pnl)-x(0)));
  s+=`<g class="hb" data-i="${i}"><rect x="0" y="${y-2}" width="${W}" height="${rowH}" fill="transparent"/>
  <text x="${L-8}" y="${y+15}" text-anchor="end" style="fill:var(--text-primary)">${c.group.length>40?c.group.slice(0,39)+'\u2026':c.group}</text>
  <rect x="${x0}" y="${y+4}" width="${w}" height="16" rx="4" fill="${c.pnl<0?'var(--series-1)':'var(--neutral)'}"/>
  ${c.pnl<0&&w>80?`<text x="${x0+6}" y="${y+16}" style="fill:#fff;font-weight:600">${fmt(c.pnl)}</text>`:`<text x="${c.pnl<0?x0-4:x0+w+4}" y="${y+16}" text-anchor="${c.pnl<0?'end':'start'}">${fmt(c.pnl)}</text>`}</g>`});
 s+=`</svg>`;$('#causeChart').innerHTML=s;
 document.querySelectorAll('#causeChart .hb').forEach(g=>{const c=cs[g.dataset.i];g.addEventListener('mousemove',e=>showTip(e,`<b>${c.group}</b><br>${c.n} bets &middot; ${c.accounts} accounts<br>Stake ${fmt(c.stake)}<br>Book P&L ${fmt(c.pnl)}<br>Edge given away ${c.edge?fmt(c.edge):'n/a (live)'}`));g.addEventListener('mouseleave',hideTip)});
 $('#causeTbl').innerHTML='<tr><th>Cause</th><th class=r>Bets</th><th class=r>Stake</th><th class=r>Book P&L</th><th class=r>Edge given</th></tr>'+cs.map(c=>`<tr><td>${c.group}</td><td class=r>${c.n}</td><td class=r>${fmt(c.stake)}</td><td class=r>${fmt(c.pnl)}</td><td class=r>${fmt(c.edge)}</td></tr>`).join('');})();

// price chart
const sel=$('#gameSel');D.games.slice().sort((a,b)=>a.pnl-b.pnl).forEach(g=>sel.insertAdjacentHTML('beforeend',`<option value="${g.game}">${g.game} ${g.match} (${fmt(g.pnl)})</option>`));
function drawPrice(gid){const S=D.series[gid],G=D.games.find(g=>g.game===gid);$('#gameInfo').textContent=`max gap ${G.max_gap} pts \u00b7 ${G.mins_off} min > 3 pts off`;
 const W=560,H=260,L=40,R=10,T=10,B=26,t0=S.t[0],t1=S.t[S.t.length-1];const all=S.ours.concat(S.fair);let lo=Math.min(...all),hi=Math.max(...all);const pad=(hi-lo)*.1+.01;lo-=pad;hi+=pad;
 const x=t=>L+(t-t0)/(t1-t0)*(W-L-R),y=v=>T+(hi-v)/(hi-lo)*(H-T-B);const path=a=>a.map((v,i)=>`${i?'L':'M'}${x(S.t[i]).toFixed(1)},${y(v).toFixed(1)}`).join('');
 let s=`<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Our price vs fair">`;
 for(let k=0;k<=4;k++){const v=lo+(hi-lo)*k/4;s+=`<line x1="${L}" x2="${W-R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--grid)"/><text x="${L-6}" y="${y(v)+4}" text-anchor="end">${(v*100).toFixed(0)}%</text>`}
 const days=5;for(let k=0;k<=days;k++){const t=t0+(t1-t0)*k/days,d=new Date(t);s+=`<text x="${x(t)}" y="${H-8}" text-anchor="middle">${d.toUTCString().slice(0,3)} ${String(d.getUTCHours()).padStart(2,'0')}:${String(d.getUTCMinutes()).padStart(2,'0')}</text>`}
 S.news.forEach(n=>{s+=`<line x1="${x(n.t)}" x2="${x(n.t)}" y1="${T}" y2="${H-B}" stroke="var(--text-secondary)" stroke-dasharray="3 3"/><text x="${x(n.t)+4}" y="${T+10}" style="fill:var(--text-primary)">${n.h} OUT</text>`});
 s+=`<path d="${path(S.fair)}" fill="none" stroke="var(--series-1)" stroke-width="2"/><path d="${path(S.ours)}" fill="none" stroke="var(--series-2)" stroke-width="2"/>`;
 S.bets.forEach((b,i)=>{const j=S.t.findIndex(t=>t>=b.t);const v=S.ours[Math.max(0,j<0?S.t.length-1:j)];s+=`<circle class="bd" data-i="${i}" cx="${x(b.t)}" cy="${y(v)}" r="5" fill="var(--text-primary)" stroke="var(--surface-1)" stroke-width="2"/>`});
 s+=`<line id="xh" y1="${T}" y2="${H-B}" stroke="var(--text-secondary)" visibility="hidden"/><rect id="hit" x="${L}" y="${T}" width="${W-L-R}" height="${H-T-B}" fill="transparent"/></svg>`;
 $('#priceChart').innerHTML=s;const svg=$('#priceChart svg'),xh=$('#xh');
 $('#hit').addEventListener('mousemove',e=>{const r=svg.getBoundingClientRect(),px=(e.clientX-r.left)/r.width*W,t=t0+(px-L)/(W-L-R)*(t1-t0);let j=S.t.findIndex(v=>v>=t);if(j<0)j=S.t.length-1;
  xh.setAttribute('x1',x(S.t[j]));xh.setAttribute('x2',x(S.t[j]));xh.setAttribute('visibility','visible');
  showTip(e,`${new Date(S.t[j]).toUTCString().slice(0,22)} UTC<br>Fair ${pct(S.fair[j])} &middot; Ours ${pct(S.ours[j])}<br>Gap ${((S.ours[j]-S.fair[j])*100).toFixed(1)} pts`)});
 $('#hit').addEventListener('mouseleave',()=>{xh.setAttribute('visibility','hidden');hideTip()});
 svg.querySelectorAll('.bd').forEach(c=>{const b=S.bets[c.dataset.i];c.addEventListener('mousemove',e=>showTip(e,`<b>${b.acct}</b> ${fmt(b.stake)}<br>${b.cause}`));c.addEventListener('mouseleave',hideTip)});}
sel.addEventListener('change',()=>drawPrice(sel.value));sel.value='g04';drawPrice('g04');

$('#gameTbl').innerHTML='<tr><th>Game</th><th>Away @ Home</th><th>Final</th><th class=r>Fair home win</th><th class=r>Fair spread</th><th class=r>Fair total</th><th class=r>Handle</th><th class=r>Book P&L</th><th class=r>Max gap</th><th class=r>Minutes off</th><th class=r>Bad bets</th></tr>'+
 D.games.slice().sort((a,b)=>a.pnl-b.pnl).map(g=>`<tr><td>${g.game}</td><td>${g.match}</td><td>${g.score}</td><td class=r>${pct(g.fair_p)}</td><td class=r>${g.fair_spread>0?'+':''}${g.fair_spread.toFixed(1)}</td><td class=r>${g.fair_total.toFixed(1)}</td><td class=r>${fmt(g.handle)}</td><td class="r ${g.pnl<0?'neg':''}">${fmt(g.pnl)}</td><td class=r>${g.max_gap} pts</td><td class=r>${g.mins_off}</td><td class=r>${g.bad_n}</td></tr>`).join('');

function drawAcc(){const f=$('#accFilter').value,q=$('#accSearch').value.toLowerCase();
 $('#accTbl').innerHTML='<tr><th>Account</th><th>Opened</th><th>Action</th><th>Group</th><th class=r>Season CLV</th><th class=r>Customer weekend P&L</th><th>Evidence</th></tr>'+
 D.accounts.filter(a=>(!f||a.action===f)&&(!q||(a.id+a.group).toLowerCase().includes(q))).map(a=>`<tr><td style="white-space:nowrap">${a.id}</td><td class=small style="white-space:nowrap">${a.signup}</td><td><span class="tag ${a.action}">${a.action.replace('_',' ')}</span></td><td>${a.group||''}</td><td class=r>${a.clv==null?'n/a':(a.clv>0?'+':'')+a.clv+'%'}</td><td class=r>${fmt(a.w_pnl)}</td><td class=small>${a.evidence}</td></tr>`).join('')}
$('#accFilter').addEventListener('change',drawAcc);$('#accSearch').addEventListener('input',drawAcc);drawAcc();

$('#bookTbl').innerHTML='<tr><th>Book</th><th class=r>Ticks</th><th class=r>Vig</th><th>Timing</th><th>Noise</th><th class=r>Our weight now (fitted)</th><th class=r>Fair weight</th></tr>'+D.books.map(b=>`<tr><td>${b.book}</td><td class=r>${b.ticks.toLocaleString()}</td><td class=r>${b.vig}%</td><td>${b.timing}</td><td>${b.noise}</td><td class=r>${b.our_w}</td><td class=r><b>${b.fair_w}</b></td></tr>`).join('');
const LD=D.extras.live_delay;$('#delayTbl').innerHTML='<tr><th class=r>Delay</th><th class=r>Courtside bets blocked (of '+LD.courtside_bets+')</th><th class=r>Other live bets re-quoted</th></tr>'+LD.table.map(r=>`<tr${r.delay_s===LD.recommended_delay_s?' style="font-weight:700"':''}><td class=r>${r.delay_s}s</td><td class=r>${r.courtside_blocked}</td><td class=r>${r.other_live_bets_rejected_pct}%</td></tr>`).join('');
const QR=D.extras.quote_risk;$('#riskLine').innerHTML=`If every quote is taken at max stake: stake ${fmt(QR.total_stake_if_all_accepted)}, expected book P&L ${fmt(QR.expected_pnl_if_all_accepted)}, <b>worst case ${fmt(-QR.worst_case_loss)}</b> (every leg wins). Largest single-game exposure: ${QR.by_game.slice().sort((a,b)=>b.worst_case-a.worst_case)[0].game_id} (${fmt(-QR.by_game.slice().sort((a,b)=>b.worst_case-a.worst_case)[0].worst_case)}). News: Miles Quarles (BOI) is OUT for n03, so BOI teammates' props are priced with his minutes re-spread.`;
function drawQ(){const q=$('#qSearch').value.toLowerCase();$('#qTbl').innerHTML='<tr><th>Request</th><th>Account</th><th class=r>Fair prob</th><th class=r>Our price</th><th class=r>Max stake</th><th>Why</th></tr>'+
 D.quotes.filter(r=>!q||(r.id+r.acct).toLowerCase().includes(q)).map(r=>`<tr><td>${r.id}</td><td>${r.acct}</td><td class=r>${pct(r.p)}</td><td class=r>${r.price==null?'decline':(r.price>0?'+':'')+r.price}</td><td class=r>${fmt(r.stake)}</td><td class=small>${r.note}</td></tr>`).join('')}
$('#qSearch').addEventListener('input',drawQ);drawQ();
</script></body></html>"""

if __name__ == "__main__":
    p = build()
    print("wrote", p)
    if "--no-open" not in sys.argv:
        webbrowser.open("file://" + p)
