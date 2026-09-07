from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Ellipse, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "work_report_assets_20260730" / "reference_paper_redesign"
PREVIEW = ROOT / "tmp" / "work_report_svg_previews"
NAME = "07_AI_Assistant_unified_contract"

INK = "#17232B"
TEXT = "#36464F"
MUTED = "#6D797F"
LINE = "#778287"
FAINT = "#DCE2E5"
PAPER = "#FBFCFC"
TEAL, TEAL_L = "#087E83", "#E6F2F2"
AMBER, AMBER_L = "#AD7427", "#F6EDDE"
BLUE, BLUE_L = "#2878A5", "#E4F0F6"
PURPLE, PURPLE_L = "#705493", "#EEE9F3"
ALARM, ALARM_L = "#B4574C", "#F6E8E5"


def style() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "DejaVu Sans"],
        "font.size": 8,
        "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })


def rr(ax, x, y, w, h, face="white", edge=LINE, lw=1.0, r=.10, z=2):
    p = FancyBboxPatch((x-w/2, y-h/2), w, h,
        boxstyle=f"round,pad=0.015,rounding_size={r}", facecolor=face,
        edgecolor=edge, linewidth=lw, zorder=z)
    ax.add_patch(p)
    return p


def txt(ax, x, y, s, size=8, color=TEXT, weight="normal", ha="center", va="center", family="Arial", z=8):
    ax.text(x, y, s, fontsize=size*1.32, color=color, fontweight=weight,
            ha=ha, va=va, fontfamily=family, linespacing=1.15, zorder=z)


def arr(ax, x1, y1, x2, y2, color=LINE, lw=1.15, dashed=False, z=1):
    ax.add_patch(FancyArrowPatch((x1,y1),(x2,y2),arrowstyle="-|>",
        mutation_scale=10, linewidth=lw, color=color,
        linestyle="--" if dashed else "-", shrinkA=0, shrinkB=0, zorder=z))


def elbow(ax, pts, color=LINE, lw=1.05, dashed=False, arrow_end=True, z=1):
    for (x1,y1),(x2,y2) in zip(pts[:-2],pts[1:-1]):
        ax.plot([x1,x2],[y1,y2],color=color,lw=lw,ls="--" if dashed else "-",zorder=z)
    if arrow_end:
        (x1,y1),(x2,y2)=pts[-2],pts[-1]
        arr(ax,x1,y1,x2,y2,color,lw,dashed,z)


def leader(ax, pts, color=FAINT):
    for (x1,y1),(x2,y2) in zip(pts[:-1],pts[1:]):
        ax.plot([x1,x2],[y1,y2],color=color,lw=.8,zorder=0)
    x,y=pts[-1]
    ax.add_patch(Circle((x,y),.035,facecolor=color,edgecolor="none",zorder=1))


def callout(ax, x, y, title, rows, color, align="left"):
    ax.plot([x,x],[y-.10,y-.10-.31*(len(rows)+1)],color=color,lw=2.2,zorder=2)
    dx=.16 if align=="left" else -.16
    ha="left" if align=="left" else "right"
    txt(ax,x+dx,y,title,7.4,INK,"bold",ha,"top")
    yy=y-.34
    for row, accent in rows:
        txt(ax,x+dx,yy,row,5.35,color if accent else TEXT,"normal",ha,"top","DejaVu Sans Mono")
        yy-=.31


def speech(ax,x,y):
    rr(ax,x,y,2.25,.78,TEAL_L,TEAL,1.2,.22)
    ax.add_patch(Polygon([(x+.47,y-.37),(x+.74,y-.67),(x+.79,y-.34)],closed=True,facecolor=TEAL_L,edgecolor=TEAL,lw=1.0,zorder=2))
    txt(ax,x-.75,y+.05,"RNAi",6.2,TEAL,"bold")
    t=[-.48,-.31,-.14,.03,.20,.37,.54]
    a=[0,.12,.07,-.06,-.12,-.02,.08]; b=[0,-.12,-.07,.06,.12,.02,-.08]
    ax.plot([x+q for q in t],[y+q for q in a],color=TEAL,lw=.8,zorder=4)
    ax.plot([x+q for q in t],[y+q for q in b],color=TEAL,lw=.8,zorder=4)
    txt(ax,x+.70,y+.03,"Which targets show\nstrong silencing evidence?",6.0,INK,"bold")


def planner(ax,x,y):
    # A split document: one plan, two user-visible semantic components.
    ax.add_patch(Polygon([(x-1.55,y+.55),(x-1.20,y+.78),(x+1.30,y+.78),(x+1.55,y+.55),(x+1.55,y-.67),(x-1.55,y-.67)],closed=True,facecolor="white",edgecolor=TEAL,lw=1.25,zorder=2))
    ax.plot([x,y+.60],[x,y-.38],color=FAINT,lw=1.0,zorder=3)
    txt(ax,x-1.33,y+.64,"TASK",5.0,TEAL,"bold","left")
    txt(ax,x-.78,y+.02,"question\ngoal\ndepends_on",5.4,TEXT,"normal")
    txt(ax,x+.18,y+.54,"ANSWER REQUIREMENT v4",5.0,TEAL,"bold","left")
    txt(ax,x+.76,y+.08,"kind · fields · scope\nsource sets · source clause",5.8,TEXT)
    rr(ax,x,y-.51,2.55,.34,TEAL_L,TEAL,.9,.08,4)
    txt(ax,x,y-.51,"ToolIntent  ·  tool + argument_intent",5.7,TEAL,"bold")


def compiler(ax,x,y):
    # Funnel = many semantic expressions narrowed to one executable contract.
    pts=[(x-1.08,y+.48),(x+1.08,y+.48),(x+.43,y-.06),(x+.25,y-.62),(x-.25,y-.62),(x-.43,y-.06)]
    ax.add_patch(Polygon(pts,closed=True,facecolor=AMBER_L,edgecolor=AMBER,lw=1.25,zorder=2))
    txt(ax,x,y+.20,"SEMANTIC COMPILER",6.6,INK,"bold")
    txt(ax,x,y-.08,"concepts → fields → parameters",5.7,AMBER,"bold")
    rr(ax,x,y-.80,2.45,.42,"white",AMBER,1.0,.10,3)
    txt(ax,x,y-.80,"ExecutableIntent v3",6.3,INK,"bold")


def shield(ax,x,y):
    # A single-aperture gate represents runtime admission, not security or authorization.
    ax.add_patch(Rectangle((x-.53,y-.47),.30,.94,facecolor=AMBER_L,edgecolor=AMBER,lw=1.2,zorder=2))
    ax.add_patch(Rectangle((x+.23,y-.47),.30,.94,facecolor=AMBER_L,edgecolor=AMBER,lw=1.2,zorder=2))
    ax.plot([x-.53,x+.53],[y+.47,y+.47],color=AMBER,lw=1.2,zorder=3)
    ax.plot([x-.13,x,x+.13],[y+.18,y-.08,y+.18],color=AMBER,lw=1.25,zorder=4)
    ax.plot([x,x],[y-.08,y-.34],color=AMBER,lw=1.25,zorder=4)
    txt(ax,x,y+.78,"RUNTIME GATE",6.1,INK,"bold")
    txt(ax,x,y-.48,"state + dependencies",5.2,AMBER,"bold")


def tool_box(ax,x,y,title,kind):
    rr(ax,x,y,2.65,.94,"white",AMBER,1.0,.12,2)
    if kind=="entity":
        ax.add_patch(Circle((x-.88,y),.18,facecolor=AMBER_L,edgecolor=AMBER,lw=1.0,zorder=3))
        ax.plot([x-.70,x-.51],[y,y],color=AMBER,lw=1.0,zorder=3)
        ax.add_patch(Rectangle((x-.51,y-.13),.28,.26,facecolor="white",edgecolor=AMBER,lw=.9,zorder=3))
    elif kind=="rows":
        ax.add_patch(Rectangle((x-1.03,y-.24),.50,.50,facecolor="white",edgecolor=AMBER,lw=.9,zorder=3))
        for dy in [.12,0,-.12]: ax.plot([x-.94,x-.64],[y+dy,y+dy],color=AMBER,lw=.65,zorder=4)
        ax.add_patch(Circle((x-.51,y-.20),.13,facecolor="none",edgecolor=AMBER,lw=1.0,zorder=4))
        ax.plot([x-.42,x-.31],[y-.29,y-.40],color=AMBER,lw=1.0,zorder=4)
    elif kind=="aggregate":
        for i,h in enumerate([.20,.38,.56]):
            ax.add_patch(Rectangle((x-1.03+i*.19,y-.28),.12,h,facecolor=AMBER_L,edgecolor=AMBER,lw=.8,zorder=3))
    else:
        ax.add_patch(Circle((x-.78,y),.27,facecolor="none",edgecolor=AMBER,lw=.9,zorder=3))
        ax.add_patch(Circle((x-.78,y),.12,facecolor=AMBER_L,edgecolor=AMBER,lw=.9,zorder=4))
        ax.plot([x-.78,x-.55],[y,y+.20],color=AMBER,lw=.9,zorder=4)
    txt(ax,x+.28,y+.10,title,6.0,INK,"bold")
    txt(ax,x+.28,y-.18,"read-only tool family",5.0,MUTED)


def evidence_ledger(ax,x,y):
    # Stacked, locked ledger is intentionally the largest module.
    for dx,dy in [(-.20,.17),(-.10,.08)]:
        rr(ax,x+dx,y+dy,5.60,1.78,"white",BLUE,.75,.16,1)
    rr(ax,x,y,5.60,1.78,BLUE_L,BLUE,1.65,.16,2)
    txt(ax,x-2.48,y+.57,"IMMUTABLE EVIDENCE LEDGER",7.8,INK,"bold","left")
    txt(ax,x-2.48,y+.27,"Every execution attempt becomes one EvidenceItem",5.7,BLUE,"bold","left")
    statuses=[("content","facts"),("empty","0 matches"),("gate-rejected","reason"),("tool-error","failure")]
    for i,(a,b) in enumerate(statuses):
        xx=x-2.26+i*1.27
        rr(ax,xx,y-.34,1.08,.58,"white",BLUE,.75,.09,3)
        txt(ax,xx,y-.25,a,5.0,INK,"bold")
        txt(ax,xx,y-.48,b,4.6,MUTED)
    # lock
    ax.add_patch(Rectangle((x+2.08,y+.29),.35,.31,facecolor="white",edgecolor=BLUE,lw=1.0,zorder=4))
    ax.add_patch(FancyBboxPatch((x+2.16,y+.50),.19,.24,boxstyle="round,pad=.01,rounding_size=.09",facecolor="none",edgecolor=BLUE,lw=1.0,zorder=4))


def judge(ax,x,y):
    # Matrix/checklist, not a gavel: this judges coverage and alignment, not truth.
    ax.add_patch(Polygon([(x,y+.66),(x+.78,y),(x,y-.66),(x-.78,y)],closed=True,facecolor=PURPLE_L,edgecolor=PURPLE,lw=1.3,zorder=2))
    for r in range(2):
        for c in range(2):
            xx=x-.25+c*.28; yy=y+.17-r*.28
            ax.add_patch(Rectangle((xx-.08,yy-.08),.16,.16,facecolor="white",edgecolor=PURPLE,lw=.7,zorder=3))
    ax.plot([x+.05,x+.13,x+.29],[y-.12,y-.21,y+.05],color=PURPLE,lw=1.2,zorder=4)
    txt(ax,x,y+.93,"JUDGE OUTPUT",6.2,INK,"bold")
    txt(ax,x,y-.91,"requirement × evidence alignment",5.2,PURPLE,"bold")


def use_tags(ax,x,y):
    # Tags project role and disposition over immutable evidence IDs; they do not rewrite evidence.
    rr(ax,x,y,2.55,1.03,"white",PURPLE,1.15,.12,2)
    txt(ax,x-1.07,y+.33,"EVIDENCE USE TAGS",5.8,INK,"bold","left")
    rows=[("E3","answer","accepted"),("E2","binding","candidate")]
    for i,(eid,role,disp) in enumerate(rows):
        yy=y+.04-i*.31
        txt(ax,x-1.05,yy,eid,5.0,BLUE,"bold","left")
        rr(ax,x-.29,yy,.78,.22,PURPLE_L,PURPLE,.6,.05,3); txt(ax,x-.29,yy,role,4.4,PURPLE,"bold")
        rr(ax,x+.61,yy,.88,.22,"#F5F3F7",PURPLE,.6,.05,3); txt(ax,x+.61,yy,disp,4.4,INK,"bold")


def stop_lane(ax,x,y):
    rr(ax,x,y,2.55,.76,"#F2F4F4",MUTED,.9,.12,2)
    ax.add_patch(Circle((x-.91,y),.16,facecolor="white",edgecolor=ALARM,lw=1.0,zorder=3))
    ax.plot([x-1.02,x-.80],[y-.11,y+.11],color=ALARM,lw=1.1,zorder=4)
    txt(ax,x+.20,y+.10,"binding / invalid / rejected",5.6,INK,"bold")
    txt(ax,x+.20,y-.16,"dependency input / trace; not claims",4.8,MUTED)


def fact_atoms(ax,x,y):
    # An atom is an explicit field-value-source triplet, not a decorative molecule.
    txt(ax,x,y+.69,"FACT ATOM",6.2,INK,"bold")
    labels=[("field","target_gene"),("value","Snf7"),("evidence_id","E3")]
    for i,(key,value) in enumerate(labels):
        yy=y+.31-i*.32
        rr(ax,x,yy,1.78,.25,"white",BLUE,.75,.05,2)
        txt(ax,x-.72,yy,key,4.25,MUTED,"bold","left")
        txt(ax,x+.72,yy,value,4.45,BLUE,"bold","right")
    txt(ax,x,y-.72,"smallest claim-citable unit",4.8,BLUE,"bold")


def answer_packet(ax,x,y):
    # Nested container exposes the actual single factual input.
    rr(ax,x,y,3.55,1.94,BLUE_L,BLUE,1.7,.20,2)
    txt(ax,x-1.53,y+.68,"ANSWER PACKET v3",7.2,INK,"bold","left")
    txt(ax,x-1.53,y+.39,"Composer's only factual input",5.4,BLUE,"bold","left")
    items=[("question",.0,.0),("tasks",.0,-.36),("uses",1.06,.0),("facts",1.06,-.36),("limitations",2.12,-.18)]
    for label,dx,dy in items:
        rr(ax,x-1.04+dx,y+.02+dy,.86,.28,"white",BLUE,.65,.06,3)
        txt(ax,x-1.04+dx,y+.02+dy,label,4.8,INK,"bold")
    # sealed edge
    ax.plot([x+1.33,x+1.60],[y-.70,y-.43],color=BLUE,lw=1.2,zorder=4)
    ax.plot([x+1.33,x+1.60],[y-.43,y-.70],color=BLUE,lw=1.2,zorder=4)


def composer(ax,x,y):
    # Nib = controlled writing from a packet, not an evidence source.
    pts=[(x,y+.58),(x+.46,y+.05),(x,y-.60),(x-.46,y+.05)]
    ax.add_patch(Polygon(pts,closed=True,facecolor="white",edgecolor=BLUE,lw=1.15,zorder=2))
    ax.add_patch(Circle((x,y-.04),.09,facecolor=BLUE_L,edgecolor=BLUE,lw=.9,zorder=3))
    ax.plot([x,y-.04],[x,y-.42],color=BLUE,lw=1.0,zorder=3)
    txt(ax,x,y+.84,"COMPOSER",6.1,INK,"bold")
    txt(ax,x,y-.83,"claim → evidence_ids",5.0,BLUE,"bold")


def response(ax,x,y):
    ax.add_patch(Polygon([(x-1.03,y+.77),(x+.73,y+.77),(x+1.03,y+.47),(x+1.03,y-.77),(x-1.03,y-.77)],closed=True,facecolor="white",edgecolor=INK,lw=1.15,zorder=2))
    ax.plot([x+.73,x+.73,x+1.03],[y+.77,y+.47,y+.47],color=INK,lw=.8,zorder=3)
    txt(ax,x-.82,y+.48,"ANSWER RESPONSE",6.3,INK,"bold","left")
    rows=[("Claim 1", "[E3]"),("Claim 2", "[E5]"),("Limitation", "partial")]
    for i,(a,b) in enumerate(rows):
        yy=y+.15-i*.29
        ax.plot([x-.80,x+.35],[yy,yy],color=FAINT,lw=1.0,zorder=3)
        txt(ax,x-.78,yy+.09,a,4.9,TEXT,"normal","left")
        txt(ax,x+.78,yy+.09,b,4.9,BLUE,"bold","right")


def draw():
    style(); OUT.mkdir(parents=True,exist_ok=True); PREVIEW.mkdir(parents=True,exist_ok=True)
    fig,ax=plt.subplots(figsize=(18.4,10.4)); ax.set_xlim(0,20.45); ax.set_ylim(0,13.2); ax.axis("off")
    txt(ax,.55,12.78,"a",13,INK,"bold","left")
    txt(ax,1.03,12.70,"The assistant narrows intent, records every attempt, and exposes only claim-citable facts",11.0,INK,"bold","left")
    txt(ax,1.03,12.27,"Unified transfer contract for database-grounded RNAi questions",6.7,MUTED,"normal","left")
    # Editorial phase labels and a restrained central spine.
    for y,label,color in [(11.34,"INTENT",TEAL),(7.90,"CONTROLLED EXECUTION",AMBER),(5.38,"EVIDENCE",BLUE),(2.26,"ANSWER ELIGIBILITY",PURPLE)]:
        txt(ax,.62,y,label,5.0,color,"bold","left")
        ax.plot([.62,1.55],[y-.13,y-.13],color=color,lw=1.2,zorder=0)
    ax.plot([9.42,9.42],[11.35,2.05],color="#E7EBED",lw=1.0,zorder=0)

    speech(ax,9.42,11.42); arr(ax,9.42,11.01,9.42,10.55,TEAL,1.2)
    planner(ax,9.42,9.82); arr(ax,9.42,9.12,9.42,8.76,TEAL,1.2)
    compiler(ax,9.42,8.10); arr(ax,9.42,7.09,9.42,6.68,AMBER,1.2)
    shield(ax,9.42,6.08)

    # Precise attached contracts; leaders replace detached card rows.
    callout(ax,.82,10.72,"PLANNER CONTRACT",[
        ("PlannerOutput",True),("tasks: Task[]",False),("tool_intents: ToolIntent[]",False),
        ("Task.requirements",True),("AnswerRequirement[]",False),("kind · fields · scope",False),
        ("scope_groups · source_sets",False)],TEAL)
    leader(ax,[(5.52,9.70),(7.34,9.70),(7.84,9.82)],TEAL)
    callout(ax,14.03,9.05,"EXECUTION CONTRACT",[
        ("ExecutableIntent v3",True),("call: id · task_id · tool · params",False),
        ("SemanticProvenance v1",True),("operation · requested_concepts",False),
        ("resolved_fields · effective_scope(s)",False),("table_group",False),
        ("GateResult",True),("allowed · decision · reason_code",False)],AMBER)
    leader(ax,[(13.86,7.72),(11.75,7.72),(10.68,7.55)],AMBER)

    # Allowed calls fan out to selected read-only tool families.
    arr(ax,9.42,5.46,9.42,5.08,AMBER,1.2)
    txt(ax,9.42,5.19,"one or more selected",5.0,AMBER,"bold")
    branch_x=[3.65,7.25,10.85,14.45]
    ax.plot([branch_x[0],branch_x[-1]],[4.82,4.82],color=AMBER,lw=1.0,zorder=0)
    ax.plot([9.42,9.42],[5.08,4.82],color=AMBER,lw=1.0,zorder=0)
    for x in branch_x: arr(ax,x,4.82,x,4.46,AMBER,1.0)
    for x,t,k in zip(branch_x,["Entity grounding","Row / text retrieval","Aggregate / compare","Numeric effect"],["entity","rows","aggregate","effect"]):
        tool_box(ax,x,3.96,t,k)
    # Tool outputs and rejected attempts all converge forward into the ledger.
    for x in branch_x: ax.plot([x,x],[3.48,3.24],color=BLUE,lw=.9,zorder=0)
    ax.plot([branch_x[0],branch_x[-1]],[3.24,3.24],color=BLUE,lw=.9,zorder=0)
    for x in branch_x: ax.add_patch(Circle((x,3.24),.035,facecolor=BLUE,edgecolor="none",zorder=1))
    arr(ax,9.42,3.24,9.42,2.99,BLUE,1.15)
    elbow(ax,[(8.35,8.04),(1.95,8.04),(1.95,3.15),(7.07,2.82)],ALARM,.85,True)
    txt(ax,3.20,7.83,"compiler rejection",4.7,ALARM,"bold","left")
    elbow(ax,[(9.88,6.07),(12.82,6.07),(12.82,3.16),(11.75,2.82)],ALARM,.85,True)
    txt(ax,12.90,5.86,"gate rejection",4.7,ALARM,"bold","left")

    evidence_ledger(ax,9.42,2.30)
    callout(ax,17.00,4.92,"EVIDENCE ITEM",[
        ("id · round · origin",True),("kind · evidence_role · status",False),
        ("tool · source_params · summary",False),("facts",True),
        ("coverage.executed_tables",False),("lineage: task_id · tool_call_id",True),
        ("source_evidence_ids",False),("semantic_provenance",False),("reason_code · elapsed_ms",False)],BLUE)
    leader(ax,[(16.82,3.08),(12.58,3.08),(12.22,2.72)],BLUE)

    # Continue below the ledger in an asymmetric answer-eligibility lane.
    arr(ax,9.42,1.38,9.42,.98,PURPLE,1.2)
    judge(ax,9.42,.22)
    # The remainder is rendered in a lower continuation strip to preserve legibility.
    ax.set_ylim(-4.10,13.2)
    arr(ax,9.42,-.45,9.42,-.84,PURPLE,1.2)
    use_tags(ax,9.42,-1.39)
    elbow(ax,[(8.80,-1.82),(8.10,-2.23),(5.30,-2.23)],MUTED,1.0)
    stop_lane(ax,5.20,-2.23)
    elbow(ax,[(10.04,-1.82),(10.78,-2.23),(11.25,-2.23)],BLUE,1.15)
    txt(ax,10.35,-1.94,"accepted answer use",4.8,BLUE,"bold")
    fact_atoms(ax,12.05,-2.23)
    arr(ax,12.72,-2.23,13.18,-2.23,BLUE,1.15)
    answer_packet(ax,14.90,-2.23)
    arr(ax,16.70,-2.23,17.02,-2.23,BLUE,1.15)
    composer(ax,17.55,-2.23)
    arr(ax,18.03,-2.23,18.28,-2.23,BLUE,1.15)
    response(ax,19.18,-2.23)

    callout(ax,.82,-.22,"USE DECISION",[
        ("JudgeOutput.tasks[]",True),("enough · accepted_evidence_ids",False),
        ("rejected_evidence",False),("missing_question_parts",False),
        ("EvidenceUse",True),("evidence_id · task_id · role",False),
        ("disposition · reason_codes",False)],PURPLE)
    leader(ax,[(5.20,-.63),(7.62,-.63),(8.58,-.21)],PURPLE)
    elbow(ax,[(8.66,.20),(7.30,-.20),(7.30,-1.05)],PURPLE,.85,True,True)
    txt(ax,7.16,-.55,"uncovered parts",4.7,PURPLE,"bold","right")
    txt(ax,7.16,-.78,"next-round request",4.7,PURPLE,"bold","right")
    txt(ax,9.42,-3.57,"Binding evidence cannot support claims. Accepted partial evidence remains usable with explicit limitations.",5.6,MUTED,"normal")

    fig.canvas.draw()
    renderer=fig.canvas.get_renderer()
    visible=[t for t in ax.texts if t.get_text().strip() and t.get_visible()]
    outside=sum(1 for t in visible if not fig.bbox.contains(*t.get_window_extent(renderer).get_points()[0]) or not fig.bbox.contains(*t.get_window_extent(renderer).get_points()[1]))
    print(f"text_objects={len(visible)} outside_figure={outside}")
    fig.savefig(OUT/f"{NAME}.svg",format="svg",facecolor="white")
    fig.savefig(PREVIEW/f"{NAME}.png",dpi=180,facecolor="white")
    plt.close(fig)


if __name__=="__main__": draw()
