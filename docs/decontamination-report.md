# BanglaTau Decontamination & Leakage Audit Report

- Status: **CLEAN (PASS)**
- Eval tasks scanned: **192**
- Train tasks scanned: **2560**
- Exact normalized prompt matches: **0**
- 8-gram Jaccard overlaps (>= 0.5): **0**
- Normalized text similarity (>= 0.88): **0**
- Parameterized `expected_actions` tool+args overlaps: **0**
- Parameterless policy/catalog getter overlaps (`args={}`, disjoint train DB/hashes): **213**
- Entity / hash / corpus decontam findings: **0**

## Corpus Decontamination Counters
```json
{
  "char_jaccard_hits": 0,
  "entity_hits": 0,
  "hash_hits": 0,
  "near_duplicate_hits": 0,
  "test_domains": 4,
  "test_final_db_hashes": 95,
  "test_ids": 103,
  "test_nid_dob_pairs": 18,
  "test_personas": 75,
  "test_phones": 38,
  "test_reference_texts": 610,
  "train_files_scanned": 64,
  "train_instructions_scanned": 43621,
  "word_ngram_hits": 0
}
```
