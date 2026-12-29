# Third-Party Notices — CSY Teochew TTS Edge

The model weights and documentation in this repository are distributed under
**CC BY-NC 4.0** (see `LICENSE`). The following notices apply to their respective portions.

- **TTS base architectures**: Matcha-TTS and HiFi-GAN. Retain upstream license texts and
  attribution; source implementations are publicly available upstream.
- **Internal teacher model**: private internal Fun-CosyVoice3 fine-tunes with the original
  virtual voice `vsyn_teo_c1`, used only to synthesize the training corpus. Teacher
  checkpoints, training configs, and synthesized audio are **not** included in this
  repository. The teacher base was trained internally using Teochew-Wild,
  `panlr/teochew_gang-gou` S001, and other non-public internal corpora.
- **Teochew-Wild** (`panlr/teochew_wild`): text/sentences used to build the synthesis text
  pool. The original dataset card/README states CC BY-NC 4.0 (with a conflicting CC BY 4.0
  mention); this project used it under stricter non-commercial research terms. Attribution
  belongs to the original dataset authors.
- **`panlr/teochew_gang-gou` S001** (CC-BY-4.0): audio used only in internal teacher model
  training; its audio and teacher outputs are not redistributed in this repository. Retain
  attribution to the original dataset authors.
- **Other internal corpora**: non-public internal corpora used internally for text and
  teacher training; not redistributed in this repository and details are not disclosed.
- **`pypengim` / `teochew-g2p`**: pronunciation rules / G2P reference data and the six shipped
  accent maps (`tts_accent.json`); retain upstream attribution and verify upstream license
  terms.

No raw datasets, internal corpora, synthesized training corpus, teacher/large models, or
training checkpoints are included in this repository.
