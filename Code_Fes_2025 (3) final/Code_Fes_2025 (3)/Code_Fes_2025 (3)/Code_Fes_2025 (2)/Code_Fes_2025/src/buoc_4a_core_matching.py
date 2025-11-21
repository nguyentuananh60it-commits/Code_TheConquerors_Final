# -*- coding: utf-8 -*-
"""
Bước 4A (CORE MATCHING): gọi module core_matching để sinh artifacts cho các bước sau.
Tạo các file:
 - output/bank_fx.csv
 - output/gl_clean.csv
 - output/scored_candidates_full.csv
 - output/matched_pairs.csv
 - output/adjusted_pairs.csv
"""
from pathlib import Path
import os
import pandas as pd
from core_matching import (
    load_and_prepare_data,
    generate_core_candidates,
    score_core_candidates,
    apply_hungarian_matching,
    postprocess_business_logic,
)

script_dir = Path(__file__).resolve().parent
root_dir = script_dir.parent
output_dir = root_dir / 'output'
output_dir.mkdir(parents=True, exist_ok=True)

force = os.environ.get('FORCE_DATA_DIR')
if force:
    data_dir = Path(force)
else:
    data_dir = root_dir / 'Fontend' / 'data'

bank_path = data_dir / 'bank_stmt.csv'
gl_path = data_dir / 'gl_entries.csv'
fx_path = data_dir / 'fx_rates.csv'

bank_df, gl_df, fx_df = load_and_prepare_data(str(bank_path), str(gl_path), str(fx_path))

cand = generate_core_candidates(bank_df, gl_df, fx_df)
scored = score_core_candidates(cand)
matched = apply_hungarian_matching(scored)
adjusted = postprocess_business_logic(matched, bank_df, gl_df)

bank_df.to_csv(output_dir / 'bank_fx.csv', index=False, encoding='utf-8')
gl_df.to_csv(output_dir / 'gl_clean.csv', index=False, encoding='utf-8')
scored.to_csv(output_dir / 'scored_candidates_full.csv', index=False, encoding='utf-8')
matched.to_csv(output_dir / 'matched_pairs.csv', index=False, encoding='utf-8')
adjusted.to_csv(output_dir / 'adjusted_pairs.csv', index=False, encoding='utf-8')

print('✓ CORE MATCHING done. Files written to output/.')
