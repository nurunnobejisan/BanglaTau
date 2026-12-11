# Conditions (`C0`–`C24` · `BanglaTau-AgriFin` `v21.0.0`)

> **Launch scope:** only `C0`–`C3` on the frozen 192-task `v1.0` core are in
> scope for a launch claim. `C4`–`C24` are experimental research tracks. See
> [`RELEASE_READINESS.md`](RELEASE_READINESS.md).

| ID | Slug | User Modality / Dialogue | Policy + Tool Environment |
|---|---|---|---|
| **C0** | `en` | English | English SOP + English tools |
| **C1** | `bn-user` | Bangla | English SOP + English tools |
| **C2** | `banglish-user` | Banglish (noisy) | English SOP + English tools |
| **C3** | `bn-full` | Bangla / mixed | Bangla SOP + Bangla tool descriptions |
| **C4** | `en-bn-policy` | English | Bangla SOP + Bangla tool descriptions |
| **C5** | `code-switch-heavy` | Heavy intra-utterance code-switching | English SOP + English tools |
| **C6** | `asr-noisy-bn` | ASR-corrupted Bangla text | Bangla SOP + Bangla tools |
| **C7** | `vision-doc` | Bangla + synthetic image receipts/LCDs | Multimodal vision verification |
| **C8** | `voice-telephony` | 8 kHz telephony spoken Bangla | Spoken number & STT evaluation |
| **C9** | `policy-rag` | Bangla / mixed | **No SOP in prompt** — KB circular retrieval (`search_policy_kb`, `get_policy_doc`) |
| **C10** | `web-gui` | Bangla / mixed | Local browser portals (`axtree` / `som` / `hybrid`) |
| **C11** | `terminal-ops` | Bangla / mixed | Isolated offline `/workspace` CLI shell (`run_shell`) |
| **C12** | `full-duplex` | Streaming barge-in voice + regional dialects | 40 ms frame clock + spoken entity capture |
| **C13** | `swarm-chaos` | Multi-MCP distributed workflows | Seeded Chaos Proxy (4–6 MCP servers) & Forge |
| **C14** | `crossborder-forge` | Cross-border (`bn-BD` / `bn-IN`) & synthesized domains | Bilingual locale parity & forged tool execution |
| **C15** | `os-cli` | Bangla / mixed | Isolated OS workspace (`run_shell`, `read_file`, `write_file`, `parse_bangla_pdf`, `query_csv`) + canonical output hashes |
| **C16** | `b2b-negotiation` | Bangla / mixed | Multi-party negotiation & escrow (`Customer`, `Merchant`, `Courier`, `Escrow`) + Pareto & privacy judge |
| **C17** | `continual-stream` | Bangla / mixed | 30-day stateful streams with bounded episodic memory & mid-stream circular drift (`ContinualGain`, `PolicyRetention`) |
| **C18** | `meta-agent` | Bangla / mixed | Autonomous Python tool/oracle synthesis (`pytest`+`mypy` verified) & adaptive Bangla/Banglish red-team probes |
| **C19** | `a2a-interop` | Bangla / mixed | Vertical MCP tools + horizontal A2A peer discovery (`/.well-known/agent.json`, Tasks/Artifacts) & zero-trust boundary audit |
| **C20** | `causal-invariants` | Bangla / mixed | Formal temporal pre-condition state-machine invariants (`outcome_pass` vs `trajectory_pass`) & causal fault attribution |
| **C21** | `southasia-parity` | Multi-script South Asian | Parallel isomorphic tasks across Bangla, Sylheti/Chittagonian/Chakma, Assamese, Hindi/Hinglish & Urdu/Roman-Urdu (`MSPI`) |
| **C22** | `field-replay` | PII-scrubbed field traces | Long-horizon multi-file batch audits, bilingual compliance deliverables (`ComplianceWorkProduct`) & Field-vs-Lab delta |
| **C23** | `autonomous-federated` | Full-stack multimodal & multilingual | Capstone synthesis of MCP + A2A (`C19`), formal invariants (`C20`), OS (`C15`), continual drift (`C17`) & Federated Registry |
| **C24** | `agrifin-seasonal-credit` | Bangla / Banglish + Policy-RAG | Seasonal agricultural credit & microfinance (`KrishiLoan`): Aman/Boro/Aus/Rabi repayments, 4% harvest rebates, flood/cyclone moratoriums, cooperative joint-liability ledgers & Shapla Pay subsidy vouchers |
