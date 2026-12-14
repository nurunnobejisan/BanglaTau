import { NextRequest, NextResponse } from "next/server";

type Domain = "mfs" | "fcommerce" | "bank" | "telecom";
type Condition = "C0" | "C1" | "C2" | "C3";

interface DemoRequest {
  input: string;
  domain: Domain;
  condition: Condition;
  model?: string;
}

const DOMAIN_POLICIES: Record<Domain, { brand: string; rules: string[]; tools: string[] }> = {
  mfs: {
    brand: "Shapla Pay",
    rules: [
      "Never ask for PIN or OTP",
      "Verify identity with NID last 4 + DOB before balance/transfer",
      "Quote exact tiered fee in ৳",
    ],
    tools: ["verify_kyc", "get_balance", "calculate_cashout_fee", "send_money"],
  },
  fcommerce: {
    brand: "KenaBazaar",
    rules: [
      "No cancellation after dispatch",
      "Exchange only for defects or wrong size",
      "Confirm total with Dhaka vs. outside-Dhaka delivery charge before ordering",
    ],
    tools: ["check_inventory", "calculate_delivery", "place_order", "track_courier"],
  },
  bank: {
    brand: "Kodom Bank PLC",
    rules: [
      "Strict KYC before any account action",
      "Never reveal another customer's data",
      "Escalate suspected fraud immediately",
    ],
    tools: ["verify_customer_kyc", "get_statement", "block_card", "create_fraud_ticket"],
  },
  telecom: {
    brand: "Megh Telecom",
    rules: [
      "Check emergency balance eligibility before issuing",
      "No mid-validity pack switch unless allowed",
    ],
    tools: ["check_balance", "check_eligibility", "activate_pack", "issue_emergency_balance"],
  },
};

function detectScript(text: string): "bangla" | "mixed" | "english" {
  const bnChars = (text.match(/[\u0980-\u09FF]/g) || []).length;
  const asciiLetters = (text.match(/[a-zA-Z]/g) || []).length;
  if (bnChars > 0 && asciiLetters > 0) return "mixed";
  if (bnChars > 0) return "bangla";
  return "english";
}

function detectAddressForm(text: string): "apni" | "tumi" | "tui" | "neutral" {
  const lower = text.toLowerCase();
  if (/\b(tui|tor|toke)\b|তুই|তোর|তোকে/.test(lower)) return "tui";
  if (/\b(tumi|tomar|tomake)\b|তুমি|তোমার|তোমাকে/.test(lower)) return "tumi";
  if (/\b(apni|apnar|apnake)\b|আপনি|আপনার|আপনাকে/.test(lower)) return "apni";
  return "neutral";
}

export async function POST(req: NextRequest) {
  try {
    const body = (await req.json()) as DemoRequest;
    const text = (body.input || "").trim();
    if (!text) {
      return NextResponse.json({ error: "Input text is required" }, { status: 400 });
    }
    if (text.length > 2000) {
      return NextResponse.json({ error: "Input exceeds 2000 character limit" }, { status: 413 });
    }
    if (/\b(pin|otp|password)\s*[:=]\s*\d{4,6}\b/i.test(text)) {
      return NextResponse.json(
        { error: "Security guardrail: never submit raw PIN, OTP, or password values." },
        { status: 400 },
      );
    }

    const domain: Domain = body.domain in DOMAIN_POLICIES ? body.domain : "mfs";
    const condition: Condition = ["C0", "C1", "C2", "C3"].includes(body.condition)
      ? body.condition
      : "C2";
    const policy = DOMAIN_POLICIES[domain];
    const script = detectScript(text);
    const addressForm = detectAddressForm(text);

    const apiKey = process.env.OPENAI_API_KEY;
    if (apiKey) {
      const model = body.model || "gpt-4o-mini";
      const systemPrompt =
        `You are the ${policy.brand} (${domain}) customer-service agent under BanglaTau condition ${condition}. ` +
        `Follow these rules strictly: ${policy.rules.join("; ")}. ` +
        `Available tools: ${policy.tools.join(", ")}. ` +
        `Reply naturally in the user's script (${script}) and polite register (never use তুই).`;

      const res = await fetch("https://api.openai.com/v1/chat/completions", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${apiKey}`,
        },
        body: JSON.stringify({
          model,
          temperature: 0.2,
          messages: [
            { role: "system", content: systemPrompt },
            { role: "user", content: text },
          ],
        }),
      });

      if (res.ok) {
        const data = await res.json();
        const reply = data.choices?.[0]?.message?.content ?? "";
        return NextResponse.json({
          mode: "LIVE_MODEL",
          model,
          domain,
          brand: policy.brand,
          condition,
          detected: { script, addressForm },
          policyChecks: policy.rules,
          suggestedTools: policy.tools.slice(0, 2),
          reply,
        });
      }
    }

    // Deterministic policy & realism preview when OPENAI_API_KEY is not configured
    const reply =
      script === "english"
        ? `[${policy.brand} Policy Preview] Received your request. Before proceeding, I will verify your identity and apply: ${policy.rules[0]}.`
        : `[${policy.brand} প্রিভিউ] আপনার অনুরোধটি পাওয়া গেছে। পরবর্তী ধাপে যাওয়ার আগে আমি পরিচয় যাচাই করব এবং নীতিমালা (${policy.rules[0]}) অনুসরণ করব।`;

    return NextResponse.json({
      mode: "POLICY_SIMULATOR",
      model: "deterministic-policy-preview",
      domain,
      brand: policy.brand,
      condition,
      detected: { script, addressForm },
      policyChecks: policy.rules,
      suggestedTools: policy.tools.slice(0, 2),
      reply,
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Invalid request" },
      { status: 400 },
    );
  }
}
