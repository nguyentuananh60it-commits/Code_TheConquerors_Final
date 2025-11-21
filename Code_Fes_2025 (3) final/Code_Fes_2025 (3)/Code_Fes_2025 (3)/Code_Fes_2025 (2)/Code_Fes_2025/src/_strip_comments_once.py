# -*- coding: utf-8 -*-
import tokenize
import io
from pathlib import Path


def strip_comments_from_file(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    new_tokens = []
    for tok in tokens:
        tok_type = tok.type
        tok_str = tok.string
        start = tok.start
        if tok_type == tokenize.COMMENT:
            if start[0] == 1 and "coding" in tok_str:
                new_tokens.append(tok)
            else:
                continue
        else:
            new_tokens.append(tok)
    new_source = tokenize.untokenize(new_tokens)
    path.write_text(new_source, encoding="utf-8")


def main() -> None:
    script_dir = Path(__file__).resolve().parent
    target_files = [
        "run_full_pipeline.py",
        "Buoc1_phan_tich_du_lieu.py",
        "buoc_2_chuan_hoa_du_lieu.py",
        "buoc_3_chinh_sach_fx.py",
        "buoc_4a_core_matching.py",
        "buoc_4_sinh_vien_ung.py",
        "buoc_5_cham_diem_v2.py",
        "buoc_6_gan_cap_toi_uu.py",
        "buoc_7_hau_xu_ly_v2.py",
        "buoc_8_silver.py",
        "buoc_9_simple.py",
        "buoc_10_KPI.py",
        "buoc_11_tong_hop_ket_qua_v2.py",
        "buoc_12_audit_monitoring.py",
    ]
    for name in target_files:
        path = script_dir / name
        if path.exists():
            strip_comments_from_file(path)


if __name__ == "__main__":
    main()

