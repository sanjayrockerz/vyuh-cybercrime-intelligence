import { NextRequest, NextResponse } from "next/server";
import {
  getDemoGraph,
  getDemoIntegrationsStatus,
  getDemoOperations,
  getDemoOverview,
  getDemoState,
} from "@/lib/demoStore";

const OUTSIDER_ID = "00000000-0000-4000-8000-000000000104";
const VIEWER_ID = "00000000-0000-4000-8000-000000000103";
const FORENSIC_ID = "00000000-0000-4000-8000-000000000102";

export async function GET(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  const { path } = await context.params;
  const userId = req.headers.get("x-dev-user-id") || "";
  const state = getDemoState();
  const route = "/" + path.join("/");

  if (userId === OUTSIDER_ID) {
    if (route === "/overview") {
      return NextResponse.json({
        ...getDemoOverview(),
        total_cases: 0,
        open_cases: 0,
        total_evidence_records: 0,
        pending_reviews: 0,
        possible_links: 0,
      });
    }
    if (route === "/cases" || route === "/evidence" || route === "/conversations" || route === "/reviews" || route === "/activity") {
      return NextResponse.json([]);
    }
    if (route === "/graph") {
      return NextResponse.json({ nodes: [], edges: [] });
    }
    return NextResponse.json(
      { detail: "User is not assigned to this case." },
      { status: 403 }
    );
  }

  if (route === "/overview") return NextResponse.json(getDemoOverview());
  if (route === "/graph") return NextResponse.json(getDemoGraph());
  if (route === "/activity") return NextResponse.json(state.activity);
  if (route === "/operations") return NextResponse.json(getDemoOperations());
  if (route === "/integrations/status") return NextResponse.json(getDemoIntegrationsStatus());
  if (route === "/engagements") {
    const cid = req.nextUrl.searchParams.get("case_id");
    const list = cid
      ? state.engagements.filter((e) => e.case_id === cid)
      : state.engagements;
    return NextResponse.json(list);
  }
  if (route === "/cases") return NextResponse.json(state.cases);
  if (route === "/evidence") return NextResponse.json(state.evidence);
  if (route === "/conversations") return NextResponse.json(state.conversations);
  if (route === "/reviews") return NextResponse.json(state.reviews);

  if (path[0] === "cases" && path.length === 2) {
    const found = state.cases.find((c) => c.id === path[1]);
    return found
      ? NextResponse.json(found)
      : NextResponse.json({ detail: "Case not found." }, { status: 404 });
  }
  if (path[0] === "cases" && path[2] === "evidence") {
    return NextResponse.json(state.evidence.filter((e) => e.case_id === path[1]));
  }
  if (path[0] === "cases" && path[2] === "observations") {
    return NextResponse.json(state.observations.filter((o) => o.case_id === path[1]));
  }
  if (path[0] === "cases" && path[2] === "report") {
    const c = state.cases.find((x) => x.id === path[1]);
    if (!c) return NextResponse.json({ detail: "Case not found." }, { status: 404 });
    const evs = state.evidence.filter((e) => e.case_id === c.id);
    const revs = state.reviews.filter((r) => r.case_id === c.id);
    return NextResponse.json({
      generated_at: new Date().toISOString(),
      case: c,
      integrity_manifest: evs.map((e) => ({
        evidence_id: e.id,
        title: e.title,
        hash_algorithm: e.hash_algorithm,
        sha256_digest: e.sha256_digest,
        acquired_at: e.acquired_at,
        bsa_63_part_a_ready: e.bsa_63_part_a_ready,
        bsa_63_part_b_signed_by_id: e.bsa_63_part_b_signed_by_id,
      })),
      approved_findings: revs
        .filter((r) => r.decision === "approved")
        .map((r) => ({
          review_id: r.id,
          target_type: r.target_type,
          target_id: r.target_id,
          rationale: r.rationale,
          decided_at: r.decided_at,
        })),
      review_history: revs,
    });
  }
  if (path[0] === "conversations" && path[2] === "messages") {
    return NextResponse.json(
      state.messages.filter((m) => m.conversation_id === path[1])
    );
  }
  if (path[0] === "conversations" && path[2] === "profile") {
    return NextResponse.json({
      possible_fraud_types: [
        { category: "investment_fraud", supporting_messages: 1 },
      ],
      financial_identifiers: {
        vpa: [{ value: "mule.test@okaxis" }],
        ifsc: [{ value: "HDFC0001234" }],
      },
      contact_identifiers: {
        phone: [{ value: "+919876543210" }],
      },
      verification_status: "unverified_ai_lead",
      cross_platform_matches: [
        { level: "possible_link", other_account: "REF-0081", review: "pending" },
      ],
    });
  }

  return NextResponse.json({ detail: "Not found" }, { status: 404 });
}

export async function POST(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  const { path } = await context.params;
  const userId = req.headers.get("x-dev-user-id") || "";
  const state = getDemoState();
  const body = await req.json().catch(() => ({}));

  if (userId === OUTSIDER_ID || userId === VIEWER_ID) {
    return NextResponse.json(
      { detail: "Current test identity lacks write permission for this action." },
      { status: 403 }
    );
  }

  // POST /cases
  if (path.length === 1 && path[0] === "cases") {
    const newCase = {
      id: `case-${Date.now()}`,
      case_number: String(body.case_number || "VY-1099"),
      title: String(body.title || "Synthetic Case"),
      scam_category: String(body.scam_category || "financial_fraud"),
      status: "open",
      jurisdiction_unit: String(body.jurisdiction_unit || "Chennai Cyber Crime Wing"),
      reported_loss_inr: Number(body.reported_loss_inr || 0),
      summary: String(body.summary || ""),
      created_by_id: userId,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };
    state.cases.unshift(newCase);
    state.activity.unshift({
      id: `act-${Date.now()}`,
      case_id: newCase.id,
      case_number: newCase.case_number,
      event_text: `Case ${newCase.case_number} created`,
      status: "completed",
      created_at: new Date().toISOString(),
    });
    return NextResponse.json(newCase, { status: 201 });
  }

  // POST /reviews/:id/decide
  if (path[0] === "reviews" && path[2] === "decide") {
    const rev = state.reviews.find((r) => r.id === path[1]);
    if (!rev) return NextResponse.json({ detail: "Review not found." }, { status: 404 });
    if (rev.target_type === "bsa_63_part_b" && userId !== FORENSIC_ID) {
      return NextResponse.json(
        { detail: "Role 'investigator' lacks permission; Forensic Expert required for BSA 63 Part B." },
        { status: 403 }
      );
    }
    rev.decision = String(body.decision || "approved");
    rev.rationale = String(body.rationale || "");
    rev.reviewer_id = userId;
    rev.decided_at = new Date().toISOString();

    const parentCase = state.cases.find((c) => c.id === rev.case_id);
    state.activity.unshift({
      id: `act-${Date.now()}`,
      case_id: rev.case_id,
      case_number: parentCase?.case_number || "VY-1042",
      event_text: `Review ${rev.decision} for ${rev.target_type}`,
      status: rev.decision === "approved" ? "completed" : "rejected",
      created_at: new Date().toISOString(),
    });
    return NextResponse.json(rev);
  }

  // POST /integrations/messaging/outbound
  if (path.join("/") === "integrations/messaging/outbound") {
    const isSec35 = String(body.message_category || "").toLowerCase() === "bnss_35_notice";
    return NextResponse.json({
      provider: body.provider || "whatsapp_cloud",
      idempotency_key: body.idempotency_key || "demo",
      status: isSec35 ? "blocked_policy" : "disabled_stub",
      live_transport_executed: false,
      error: isSec35
        ? {
            code: "POLICY_BNSS_SEC35_BLOCKED",
            message:
              "Automated WhatsApp/Telegram service of BNSS Section 35 appearance notices is prohibited (Satender Kumar Antil).",
            policy_blocked: true,
          }
        : {
            code: "INTEGRATION_DISABLED",
            message:
              "WhatsApp Cloud API is disabled until authorized test credentials are configured.",
            policy_blocked: false,
          },
      checked_at: new Date().toISOString(),
    });
  }

  // POST /cases/:id/analyze
  if (path[0] === "cases" && path[2] === "analyze") {
    return NextResponse.json({
      task_type: body.task_type || "extraction",
      summary:
        "Bounded synthetic analysis completed. All findings require mandatory human officer review.",
      human_review_required: true,
      review_reason: "Mandatory officer/forensic verification before evidentiary or freeze action.",
      completeness_items: [
        {
          requirement: "T0 SHA-256 integrity hash at acquisition",
          satisfied: true,
          statutory_basis: "BSA 2023 Sec 63(4) Part A",
          notes: "Hash sealed at acquisition.",
        },
        {
          requirement: "BSA Section 63 Part B human forensic expert signature",
          satisfied: false,
          statutory_basis: "BSA 2023 Sec 63(4) Schedule Part B",
          notes: "Pending human forensic expert sign-off (never automated).",
        },
      ],
    });
  }

  // POST /conversations
  if (path.length === 1 && path[0] === "conversations") {
    const newConv = {
      id: `conv-${Date.now()}`,
      case_id: String(body.case_id || state.cases[0]?.id || "case-vy-1042"),
      provider: String(body.provider || "telegram_bot"),
      external_thread_id: String(body.external_thread_id || "demo-thread"),
      participant_label: String(body.participant_label || "Consenting Test Account"),
      consent_opt_in: Boolean(body.consent_opt_in),
      csw_expires_at: null,
      status: "active",
      created_at: new Date().toISOString(),
    };
    state.conversations.unshift(newConv);
    return NextResponse.json(newConv, { status: 201 });
  }

  // POST /engagements
  if (path.length === 1 && path[0] === "engagements") {
    const newEng = {
      id: `eng-${Date.now()}`,
      case_id: String(body.case_id || state.cases[0]?.id || "case-vy-1042"),
      conversation_id: String(body.conversation_id || ""),
      status: "pending_approval",
      status_reason: "Awaiting investigator approval.",
      replies_sent: 0,
      max_autonomous_replies: 5,
      objective: String(body.objective || "Identify payment and contact details"),
    };
    state.engagements.unshift(newEng);
    return NextResponse.json(newEng, { status: 201 });
  }

  // POST /engagements/:id/:verb
  if (path[0] === "engagements" && path.length === 3) {
    const eng = state.engagements.find((e) => e.id === path[1]);
    if (!eng) return NextResponse.json({ detail: "Engagement not found." }, { status: 404 });
    const verb = path[2];
    if (verb === "approve" || verb === "resume" || verb === "release") {
      eng.status = "active";
      eng.status_reason = `Transitioned via ${verb}`;
    } else if (verb === "pause") {
      eng.status = "paused";
      eng.status_reason = "Paused by investigator";
    } else if (verb === "takeover") {
      eng.status = "manual";
      eng.status_reason = "Manual investigator control";
    } else if (verb === "stop") {
      eng.status = "stopped";
      eng.status_reason = String(body.reason || "Stopped by investigator");
    } else if (verb === "manual-message") {
      state.messages.push({
        id: `msg-${Date.now()}`,
        conversation_id: eng.conversation_id,
        provider: "telegram_bot",
        provider_message_id: `manual.${Date.now()}`,
        direction: "outbound",
        sender_external_id: "investigator",
        body_text: String(body.body_text || ""),
        delivery_status: "disabled_stub",
        occurred_at: new Date().toISOString(),
      });
    }
    return NextResponse.json(eng);
  }

  // POST /cases/:id/exports/:fmt
  if (path[0] === "cases" && path[2] === "exports" && path[3]) {
    const c = state.cases.find((x) => x.id === path[1]);
    if (!c) return NextResponse.json({ detail: "Case not found." }, { status: 404 });
    const payload = JSON.stringify(
      {
        case: c,
        evidence: state.evidence.filter((e) => e.case_id === c.id),
        exported_at: new Date().toISOString(),
        note: "Synthetic Demo API export",
      },
      null,
      2
    );
    return new NextResponse(payload, {
      status: 200,
      headers: {
        "Content-Type": "application/json",
        "Content-Disposition": `attachment; filename="${c.case_number}_export.${path[3]}"`,
        "x-content-sha256": "demo-sha256-synthetic",
        "x-export-time": new Date().toISOString(),
      },
    });
  }

  return NextResponse.json({ detail: "Not implemented in synthetic demo mode" }, { status: 404 });
}
