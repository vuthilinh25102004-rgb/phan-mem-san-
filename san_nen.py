import csv
import os
import sys

import numpy as np
import matplotlib

if "--khong-hien" in sys.argv:
    matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.tri as mtri
from matplotlib.cm import ScalarMappable
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.path import Path
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

FILE_MAC_DINH = "DTM_mo_rong_huu_co_bun.xlsx"
FILE_RANH = "ranh_gioi_XY.csv"
FILE_TAM_GIAC = "Tam_giac_TIN.csv"
THU_MUC_KET_QUA = "ket_qua"
HE_SO_DAM_CHAT = 1.00
MAT_CAT_N = None
MAT_CAT_E = None

MAU_DAO, MAU_DAP, MAU_GIUA = "#ec4647", "#257de0", "#efefef"
MAU_HC, MAU_BUN = "#3d9a5b", "#8c6d3f"
MUC_CHINH, MUC_PHU, LUOI, TRUC = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
CMAP = LinearSegmentedColormap.from_list("dao_dap", [MAU_DAO, MAU_GIUA, MAU_DAP])


def so(v, n=0):
    v = round(float(v), n) + 0.0
    return f"{v:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def thu_muc_script():
    return os.path.dirname(os.path.abspath(__file__))


def tim_file(ten):
    for d in ("", thu_muc_script(), "giainen", os.path.join(thu_muc_script(), "giainen")):
        p = os.path.join(d, ten) if d else ten
        if os.path.isfile(p):
            return p
    return None


def la_xlsx(p):
    return p.lower().endswith((".xlsx", ".xlsm"))


def doc_bang(p, sheet=None):
    if la_xlsx(p):
        try:
            import openpyxl
        except ImportError:
            raise SystemExit("Cần openpyxl để đọc .xlsx:  pip install openpyxl")
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        if sheet is None:
            ws = wb["Du_lieu"] if "Du_lieu" in wb.sheetnames else wb.worksheets[0]
        elif sheet in wb.sheetnames:
            ws = wb[sheet]
        else:
            wb.close()
            return None
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close()
        return rows
    with open(p, encoding="utf-8-sig", newline="") as f:
        return [r for r in csv.reader(f) if r]


def so_hoc(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def doc_diem(p):
    rows = doc_bang(p)
    head = [str(c).strip().lower() if c is not None else "" for c in rows[0]]

    def cot(khoa, bat_buoc=False):
        for i, h in enumerate(head):
            if khoa in h:
                return i
        if bat_buoc:
            raise SystemExit(f"Không thấy cột '{khoa}' trong {os.path.basename(p)}. "
                             f"Tiêu đề hiện có: {rows[0]}")
        return None

    c = [cot("point", True), cot("easting", True), cot("northing", True),
         cot("z_existing", True), cot("z_design", True), cot("organic"), cot("mud")]
    kq = []
    for r in rows[1:]:
        v = [so_hoc(r[i]) if i is not None and i < len(r) else None for i in c]
        if None in v[:5]:
            continue
        kq.append(v[:5] + [v[5] or 0.0, v[6] or 0.0])
    if not kq:
        raise SystemExit("Không đọc được dòng dữ liệu số nào.")
    a = np.array(kq)
    return dict(zip(["id", "x", "y", "zt", "zk", "hc", "bun"], a.T))


def la_tam_giac(p):
    try:
        with open(p, encoding="utf-8-sig") as f:
            return "triangle" in f.readline().lower()
    except (OSError, UnicodeDecodeError):
        return False


def doc_tam_giac(p, id_idx):
    rows = doc_bang(p, "Tam_giac_TIN") if la_xlsx(p) else doc_bang(p)
    if not rows:
        return None
    try:
        return np.array([[id_idx[int(float(c))] for c in r[1:4]] for r in rows[1:]])
    except (KeyError, ValueError, IndexError, TypeError):
        return None


def doc_tham_chieu(p):
    rows = doc_bang(p, "Ket_qua_tham_chieu") if la_xlsx(p) else None
    kq = {}
    for r in rows or []:
        if len(r) >= 2 and r[0] is not None and so_hoc(r[1]) is not None:
            kq[str(r[0]).strip()] = so_hoc(r[1])
    return kq


def dao_dap_tam_giac(A, d):
    if min(d) >= 0:
        return 0.0, A * sum(d) / 3, 0.0, (A if sum(d) > 0 else 0.0)
    if max(d) <= 0:
        return -A * sum(d) / 3, 0.0, A, 0.0
    duong = [v >= 0 for v in d]
    i = duong.index(True) if sum(duong) == 1 else duong.index(False)
    a = d[i]
    b, c = (d[j] for j in range(3) if j != i)
    ti_le = (a / (a - b)) * (a / (a - c))
    v_le = A * ti_le * a / 3
    v_con_lai = A * sum(d) / 3 - v_le
    s_le, s_con = A * ti_le, A * (1 - ti_le)
    if a > 0:
        return -v_con_lai, v_le, s_con, s_le
    return -v_le, v_con_lai, s_le, s_con


def dien_tich_tam_giac(x, y, T):
    return 0.5 * np.abs((x[T[:, 1]] - x[T[:, 0]]) * (y[T[:, 2]] - y[T[:, 0]])
                        - (x[T[:, 2]] - x[T[:, 0]]) * (y[T[:, 1]] - y[T[:, 0]]))


def tinh_khoi_luong(x, y, dz, T, trong):
    A = dien_tich_tam_giac(x, y, T)
    tong = np.zeros(4)
    for k in np.flatnonzero(trong):
        if A[k] < 1e-12:
            continue
        i, j, m = T[k]
        tong += dao_dap_tam_giac(A[k], (dz[i], dz[j], dz[m]))
    return tong


def khoi_luong_lop(x, y, t, T, trong):
    A = dien_tich_tam_giac(x, y, T)
    return float((A * t[T].sum(axis=1) / 3)[trong].sum())


def dat_kieu():
    plt.rcParams.update({
        "figure.facecolor": "white", "axes.facecolor": "white",
        "axes.edgecolor": TRUC, "axes.labelcolor": MUC_PHU, "text.color": MUC_CHINH,
        "xtick.color": MUC_PHU, "ytick.color": MUC_PHU,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": False, "font.size": 10,
    })


def buoc_dep(khoang, so_khoang):
    for b in (0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 2.5, 5, 10, 20, 25, 50, 100):
        if khoang / b <= so_khoang:
            return b
    return 100.0


def xep_nhan(vals, gap):
    thu_tu = sorted(range(len(vals)), key=lambda i: vals[i])
    pos = [vals[i] for i in thu_tu]
    for k in range(1, len(pos)):
        pos[k] = max(pos[k], pos[k - 1] + gap)
    dich = (sum(vals) - sum(pos)) / len(pos)
    kq = [0.0] * len(vals)
    for k, i in enumerate(thu_tu):
        kq[i] = pos[k] + dich
    return kq


def ve_ban_do_va_cot(x, y, zs, dz, T, trong, ranh, kq, v_hc, v_bun, ket_luan, duong_dan):
    v_dao, v_dap, s_dao, s_dap = kq
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(13, 6), gridspec_kw={"width_ratios": [1.7, 1]})
    tri = mtri.Triangulation(x, y, T[trong])
    m = max(np.abs(dz).max(), 1e-9)
    b = buoc_dep(m, 5)
    k = int(np.ceil(m / b - 1e-9))
    muc = np.arange(-k, k + 1) * b
    fill = ax.tricontourf(tri, dz, levels=muc, cmap=CMAP, norm=Normalize(-k * b, k * b))
    if dz.min() < 0 < dz.max():
        ax.tricontour(tri, dz, levels=[0], colors=MUC_CHINH, linewidths=1.8)
    if np.ptp(zs) > 1e-6:
        bz = buoc_dep(np.ptp(zs), 8)
        mz = np.arange(np.floor(zs.min() / bz) * bz, zs.max() + bz, bz)
        cs = ax.tricontour(tri, zs, levels=mz, colors=MUC_PHU, linewidths=0.8, alpha=0.9)
        ax.clabel(cs, fmt="%.1f", fontsize=7)
    ax.plot(x, y, ".", ms=2.5, color=MUC_PHU, alpha=0.5)
    if ranh is not None:
        ax.plot(ranh[:, 0], ranh[:, 1], color=MUC_CHINH, lw=1.2)
    dzt = dz[T].mean(axis=1)
    px, py = x[T].mean(axis=1), y[T].mean(axis=1)
    A = dien_tich_tam_giac(x, y, T)
    for ten, dk, v in (("ĐÀO", dzt < 0, v_dao), ("ĐẮP", dzt > 0, v_dap)):
        mk = trong & dk & (A > 0)
        if mk.any():
            ax.text(np.average(px[mk], weights=A[mk]), np.average(py[mk], weights=A[mk]),
                    f"{ten}\n{so(v)} m³", ha="center", va="center", fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.35", fc="white", ec=TRUC, alpha=0.92))
    ax.set_aspect("equal")
    ax.set_xlabel("Easting E (m)")
    ax.set_ylabel("Northing N (m)")
    ax.set_title("Chênh cao: thiết kế − mặt sau bóc", loc="left", fontweight="bold")
    cb = fig.colorbar(fill, ax=ax, ticks=muc, shrink=0.85, pad=0.02)
    cb.ax.set_yticklabels(["0" if v == 0 else f"{v:+g}" for v in muc])
    cb.set_label("Chênh cao (m):  âm = đào,  dương = đắp")
    ax.legend(handles=[
        Line2D([0], [0], color=MUC_CHINH, lw=1.8, label="Đường không (ranh đào/đắp)"),
        Line2D([0], [0], color=MUC_PHU, lw=0.8, label="Đồng mức mặt sau bóc (m)"),
        Line2D([0], [0], marker=".", color=MUC_PHU, lw=0, alpha=0.6, label="Điểm đo")],
        loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3, frameon=False, fontsize=8.5)

    ten = ["Đào\n(đất tốt)", "Đắp", "Bóc\nhữu cơ", "Bóc\nbùn"]
    val = [v_dao, v_dap, v_hc, v_bun]
    ax2.bar(range(4), val, color=[MAU_DAO, MAU_DAP, MAU_HC, MAU_BUN], width=0.6)
    top = max(max(val), 1e-9)
    for i, v in enumerate(val):
        ax2.text(i, v + top * 0.02, f"{so(v)} m³", ha="center", va="bottom", fontweight="bold",
                 fontsize=9)
    ax2.set_xticks(range(4))
    ax2.set_xticklabels(ten)
    ax2.set_ylim(0, top * 1.15)
    ax2.yaxis.grid(True, color=LUOI)
    ax2.set_axisbelow(True)
    ax2.set_ylabel("Khối lượng (m³)")
    ax2.set_title("Khối lượng", loc="left", fontweight="bold")
    ax2.text(0.5, -0.2, ket_luan, transform=ax2.transAxes, ha="center", va="top",
             fontweight="bold", color=MUC_CHINH)
    ax2.text(0.5, -0.27, f"Bóc bỏ (không dùng đắp): {so(v_hc + v_bun)} m³",
             transform=ax2.transAxes, ha="center", va="top", color=MUC_PHU)
    fig.tight_layout()
    fig.savefig(duong_dan, dpi=160, bbox_inches="tight")
    return fig


def ve_chieu_day(x, y, hc, bun, T, trong, ranh, v_hc, v_bun, dien_tich, duong_dan):
    fig, axs = plt.subplots(1, 2, figsize=(12.5, 5.6))
    tri = mtri.Triangulation(x, y, T[trong])
    for ax, t, mau, ten, v in ((axs[0], hc, MAU_HC, "Lớp hữu cơ", v_hc),
                               (axs[1], bun, MAU_BUN, "Lớp bùn", v_bun)):
        tmax = max(t.max(), 1e-9)
        b = buoc_dep(tmax, 6)
        muc = np.arange(0, tmax + b, b)
        cm = LinearSegmentedColormap.from_list("c", ["#f4f4f4", mau])
        cf = ax.tricontourf(tri, t, levels=muc, cmap=cm, vmin=0, vmax=muc[-1])
        ax.plot(x, y, ".", ms=2.5, color=MUC_PHU, alpha=0.5)
        if ranh is not None:
            ax.plot(ranh[:, 0], ranh[:, 1], color=MUC_CHINH, lw=1.2)
        i = int(np.argmax(t))
        ax.annotate(f"dày nhất {so(t[i], 2)} m", (x[i], y[i]), xytext=(14, 14),
                    textcoords="offset points", fontweight="bold",
                    arrowprops=dict(arrowstyle="-", color=MUC_PHU))
        fig.colorbar(cf, ax=ax, shrink=0.85, pad=0.02).set_label("Chiều dày (m)")
        ax.set_aspect("equal")
        ax.set_xlabel("Easting E (m)")
        ax.set_ylabel("Northing N (m)")
        ax.set_title(f"{ten}: {so(v)} m³  (dày TB {so(v / dien_tich, 2)} m)",
                     loc="left", fontweight="bold")
    fig.tight_layout()
    fig.savefig(duong_dan, dpi=160, bbox_inches="tight")
    return fig


def ve_mat_cat(x, y, zt, zs, zk, ranh, T, n0, e0, duong_dan):
    tri = mtri.Triangulation(x, y, T)
    fig, axs = plt.subplots(2, 1, figsize=(11, 8.8))
    for ax, theo, v0, lo, hi in ((axs[0], "E", n0, x.min(), x.max()),
                                 (axs[1], "N", e0, y.min(), y.max())):
        s = np.linspace(lo, hi, 700)
        xs, ys = (s, np.full_like(s, v0)) if theo == "E" else (np.full_like(s, v0), s)
        c = [np.ma.filled(mtri.LinearTriInterpolator(tri, z)(xs, ys), np.nan) for z in (zt, zs, zk)]
        if ranh is not None:
            ngoai = ~Path(ranh).contains_points(np.column_stack([xs, ys]))
            for a in c:
                a[ngoai] = np.nan
        a, b, k = c
        ok = np.isfinite(a) & np.isfinite(b) & np.isfinite(k)
        ax.fill_between(s, a, b, where=ok, color=MAU_BUN, alpha=0.40, lw=0)
        ax.fill_between(s, b, k, where=ok & (k >= b), interpolate=True, color=MAU_DAP, alpha=0.35, lw=0)
        ax.fill_between(s, b, k, where=ok & (k < b), interpolate=True, color=MAU_DAO, alpha=0.35, lw=0)
        ax.plot(s, a, color=MUC_PHU, lw=1.6, ls="--")
        ax.plot(s, b, color=MAU_BUN, lw=1.8)
        ax.plot(s, k, color=MUC_CHINH, lw=2)
        if ok.any():
            j = np.flatnonzero(ok)[-1]
            ymin, ymax = np.nanmin([a, b, k]), np.nanmax([a, b, k])
            ys_nhan = xep_nhan([a[j], b[j], k[j]], 0.07 * (ymax - ymin))
            for ten, y0, y1, mau in zip(("Tự nhiên", "Sau bóc", "Thiết kế"), (a[j], b[j], k[j]),
                                        ys_nhan, (MUC_PHU, MAU_BUN, MUC_CHINH)):
                ax.annotate(ten, (s[j], y0), xytext=(s[j] + 0.012 * (hi - lo), y1),
                            textcoords="data", ha="left", va="center", color=mau,
                            fontweight="bold", annotation_clip=False)
        ax.set_xlim(lo, hi + 0.14 * (hi - lo))
        ax.yaxis.grid(True, color=LUOI)
        ax.set_axisbelow(True)
        ax.set_xlabel("Easting E (m)" if theo == "E" else "Northing N (m)")
        ax.set_ylabel("Cao độ (m)")
        ax.set_title(f"Mặt cắt dọc theo {theo} tại {'N' if theo == 'E' else 'E'} = {v0:g} m",
                     loc="left", fontweight="bold")
    fig.legend(handles=[
        Patch(facecolor=MAU_DAP, alpha=0.35, label="Đắp"),
        Patch(facecolor=MAU_DAO, alpha=0.35, label="Đào"),
        Patch(facecolor=MAU_BUN, alpha=0.40, label="Bóc bỏ (hữu cơ + bùn)")],
        loc="lower center", ncol=3, frameon=False)
    fig.tight_layout(rect=[0, 0.04, 1, 1])
    fig.savefig(duong_dan, dpi=160)
    return fig


def ve_3d(x, y, zt, zs, zk, dz, T, trong, duong_dan):
    Tt = T[trong]
    fig = plt.figure(figsize=(11, 7.5))
    ax = fig.add_subplot(111, projection="3d")
    m = max(np.abs(dz).max(), 1e-9)
    norm = Normalize(-m, m)
    dx, dy = np.ptp(x), np.ptp(y)
    zlo, zhi = min(zt.min(), zs.min(), zk.min()), max(zt.max(), zs.max(), zk.max())
    ve = 0.35 * max(dx, dy) / max(zhi - zlo, 1e-9)

    P = np.stack([x[Tt], y[Tt], zs[Tt] * ve], axis=-1)
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    n *= np.where(n[:, 2:3] < 0, -1, 1)
    anh_sang = np.array([-0.6, -0.5, 0.8])
    anh_sang /= np.linalg.norm(anh_sang)
    do_sang = 0.55 + 0.45 * np.clip(n @ anh_sang, 0, 1)
    mau = CMAP(norm(dz[Tt].mean(axis=1)))
    mau[:, :3] = np.clip(mau[:, :3] * do_sang[:, None], 0, 1)

    ax.add_collection3d(Poly3DCollection(np.stack([x[Tt], y[Tt], zs[Tt]], axis=-1), facecolors=mau,
                                         edgecolor=(0, 0, 0, 0.10), linewidths=0.3))
    ax.add_collection3d(Poly3DCollection(np.stack([x[Tt], y[Tt], zk[Tt]], axis=-1),
                                         facecolors="#bdbdbd", edgecolor="none", alpha=0.30))
    ax.add_collection3d(Poly3DCollection(np.stack([x[Tt], y[Tt], zt[Tt]], axis=-1),
                                         facecolors=MAU_BUN, edgecolor="none", alpha=0.18))
    ax.set_xlim(x.min(), x.max())
    ax.set_ylim(y.min(), y.max())
    ax.set_zlim(zlo, zhi)
    ax.set_box_aspect((dx, dy, 0.35 * max(dx, dy)))
    ax.view_init(elev=28, azim=-58)
    ax.set_xlabel("E (m)", labelpad=8)
    ax.set_ylabel("N (m)", labelpad=8)
    ax.set_zlabel("Cao độ (m)", labelpad=14)
    ax.set_title(f"Mô hình 3D (trục đứng phóng đại ×{ve:.0f})", loc="left", fontweight="bold")
    ax.legend(handles=[
        Patch(facecolor="#bdbdbd", alpha=0.6, label="Mặt thiết kế"),
        Patch(facecolor=MAU_BUN, alpha=0.4, label="Mặt tự nhiên (trước bóc)"),
        Patch(facecolor=MAU_DAO, label="Mặt sau bóc – phải đào"),
        Patch(facecolor=MAU_DAP, label="Mặt sau bóc – phải đắp")],
        loc="upper left", frameon=False)
    fig.colorbar(ScalarMappable(norm=norm, cmap=CMAP), ax=ax, shrink=0.6, pad=0.2,
                 label="Chênh cao thiết kế − sau bóc (m)")
    fig.savefig(duong_dan, dpi=160)
    return fig


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    hien = "--khong-hien" not in sys.argv

    p = tim_file(args[0] if args else FILE_MAC_DINH)
    if p is None:
        raise SystemExit(f"Không tìm thấy file dữ liệu: {args[0] if args else FILE_MAC_DINH}")
    ranh_p = tg_p = None
    for ten in args[1:]:
        q = tim_file(ten)
        if q is None:
            raise SystemExit(f"Không tìm thấy file: {ten}")
        if la_tam_giac(q):
            tg_p = q
        else:
            ranh_p = q
    if not args:
        ranh_p, tg_p = tim_file(FILE_RANH), tim_file(FILE_TAM_GIAC)

    d = doc_diem(p)
    x, y, zt, zk, hc, bun = d["x"], d["y"], d["zt"], d["zk"], d["hc"], d["bun"]
    zs = zt - hc - bun
    if len(x) < 3:
        raise SystemExit("Cần ít nhất 3 điểm.")
    id_idx = {int(v): i for i, v in enumerate(d["id"])}

    T = doc_tam_giac(tg_p, id_idx) if tg_p else (doc_tam_giac(p, id_idx) if la_xlsx(p) else None)
    if T is None:
        try:
            T = mtri.Triangulation(x, y).triangles
        except (ValueError, RuntimeError) as e:
            raise SystemExit(f"Không dựng được lưới tam giác: {e}")
        print("Không có danh sách tam giác kèm theo: dùng Delaunay tự động.")
    else:
        print(f"Dùng danh sách tam giác kèm theo ({len(T)} tam giác).")

    ranh = None
    trong = np.ones(len(T), bool)
    if ranh_p:
        rr = [[so_hoc(c) for c in r[:2]] for r in doc_bang(ranh_p)]
        rr = np.array([r for r in rr if None not in r])
        tam = np.column_stack([x[T].mean(axis=1), y[T].mean(axis=1)])
        tr = Path(rr).contains_points(tam)
        if tr.any():
            ranh, trong = rr, tr
        else:
            print("Cảnh báo: ranh giới không chứa tam giác nào, bỏ qua ranh giới.")

    dz_tn, dz_sau = zk - zt, zk - zs
    tn = tinh_khoi_luong(x, y, dz_tn, T, trong)
    sau = tinh_khoi_luong(x, y, dz_sau, T, trong)
    v_hc = khoi_luong_lop(x, y, hc, T, trong)
    v_bun = khoi_luong_lop(x, y, bun, T, trong)
    dien_tich = float(dien_tich_tam_giac(x, y, T)[trong].sum())
    v_dao, v_dap, s_dao, s_dap = sau
    chenh = v_dao - v_dap * HE_SO_DAM_CHAT
    if abs(chenh) < 0.5:
        ket_luan = "Cân bằng đào đắp"
    elif chenh > 0:
        ket_luan = f"Thừa đất tốt: {so(chenh)} m³ (K = {HE_SO_DAM_CHAT:g})"
    else:
        ket_luan = f"Thiếu đất: cần bổ sung {so(-chenh)} m³ (K = {HE_SO_DAM_CHAT:g})"

    print("=" * 66)
    print(f"Số điểm: {len(x)}   Số tam giác: {int(trong.sum())}   Diện tích: {so(dien_tich, 2)} m²")
    print("-" * 66)
    print("Trên mặt tự nhiên (chưa bóc):")
    print(f"  Đào {so(tn[0], 2):>12} m³     Đắp {so(tn[1], 2):>12} m³")
    print("Bóc bỏ (không dùng để đắp):")
    print(f"  Hữu cơ {so(v_hc, 2):>9} m³     Bùn {so(v_bun, 2):>12} m³     "
          f"Tổng {so(v_hc + v_bun, 2):>10} m³")
    print("Trên mặt sau bóc:")
    print(f"  Đào {so(v_dao, 2):>12} m³     Đắp {so(v_dap, 2):>12} m³")
    print(f"  Diện tích vùng đào {so(s_dao, 2)} m², vùng đắp {so(s_dap, 2)} m²")
    print(f"Đào − đắp (sau bóc) : {so(v_dao - v_dap, 2)} m³")
    print(f"Kết luận            : {ket_luan}")
    tc = doc_tham_chieu(p)
    ss = [("Dao tren mat tu nhien m3", tn[0]), ("Dap tren mat tu nhien m3", tn[1]),
          ("Khoi luong boc huu co m3", v_hc), ("Khoi luong boc bun m3", v_bun),
          ("Dao sau boc m3", v_dao), ("Dap sau boc m3", v_dap)]
    ss = [(k, v) for k, v in ss if k in tc]
    if ss:
        print("-" * 66)
        print("Đối chiếu đáp số tham chiếu (tính được | tham chiếu | lệch):")
        for k, v in ss:
            print(f"  {k[:-3]:<28}{so(v, 2):>11}{so(tc[k], 2):>12}{so(v - tc[k], 3):>10}")
    print("=" * 66)

    thu_muc = os.path.join(thu_muc_script(), THU_MUC_KET_QUA)
    os.makedirs(thu_muc, exist_ok=True)
    with open(os.path.join(thu_muc, "ket_qua_khoi_luong.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Chỉ tiêu", "Giá trị", "Đơn vị"])
        w.writerow(["Diện tích", round(dien_tich, 2), "m2"])
        w.writerow(["Đào trên mặt tự nhiên", round(tn[0], 2), "m3"])
        w.writerow(["Đắp trên mặt tự nhiên", round(tn[1], 2), "m3"])
        w.writerow(["Bóc hữu cơ", round(v_hc, 2), "m3"])
        w.writerow(["Bóc bùn", round(v_bun, 2), "m3"])
        w.writerow(["Tổng bóc bỏ", round(v_hc + v_bun, 2), "m3"])
        w.writerow(["Đào sau bóc", round(v_dao, 2), "m3"])
        w.writerow(["Đắp sau bóc", round(v_dap, 2), "m3"])
        w.writerow(["Đào trừ đắp sau bóc", round(v_dao - v_dap, 2), "m3"])
        w.writerow(["Diện tích vùng đào", round(s_dao, 2), "m2"])
        w.writerow(["Diện tích vùng đắp", round(s_dap, 2), "m2"])
        w.writerow(["Hệ số đầm chặt K", HE_SO_DAM_CHAT, ""])
        w.writerow(["Kết luận", ket_luan, ""])

    dat_kieu()
    i = int(np.argmax(bun)) if bun.max() > 0 else None
    n0 = MAT_CAT_N if MAT_CAT_N is not None else (y[i] if i is not None else (y.min() + y.max()) / 2)
    e0 = MAT_CAT_E if MAT_CAT_E is not None else (x[i] if i is not None else (x.min() + x.max()) / 2)
    ve_ban_do_va_cot(x, y, zs, dz_sau, T, trong, ranh, sau, v_hc, v_bun, ket_luan,
                     os.path.join(thu_muc, "01_ban_do_va_khoi_luong.png"))
    ve_mat_cat(x, y, zt, zs, zk, ranh, T, n0, e0, os.path.join(thu_muc, "02_mat_cat.png"))
    ve_3d(x, y, zt, zs, zk, dz_sau, T, trong, os.path.join(thu_muc, "03_mo_hinh_3d.png"))
    ve_chieu_day(x, y, hc, bun, T, trong, ranh, v_hc, v_bun, dien_tich,
                 os.path.join(thu_muc, "04_chieu_day_boc.png"))
    print(f"Đã lưu kết quả và 4 ảnh vào: {thu_muc}")

    if hien:
        plt.show()
    else:
        plt.close("all")


if __name__ == "__main__":
    main()
