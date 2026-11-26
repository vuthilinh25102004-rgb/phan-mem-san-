import io
import os
import tempfile
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.tri as mtri
from matplotlib.path import Path
import numpy as np
import pandas as pd
import streamlit as st

# Nhập trực tiếp các hàm xử lý từ file san_nen.py của bạn
import san_nen as sn

# Cấu hình trang web
st.set_page_config(
    page_title="Tính khối lượng San Nền DTM",
    page_icon="🏗️",
    layout="wide"
)

st.title("🏗️ PHẦN MỀM TÍNH KHỐI LƯỢNG SAN NỀN TỪ HAI BỀ MẶT DTM")
st.caption("Đồ án môn học – Tác giả: Vũ Thị Thùy Linh | Lớp: XDDD&CN 1")

# --- THANH BÊN (SIDEBAR) NHẬP DỮ LIỆU & THAM SỐ ---
with st.sidebar:
    st.header("1. Dữ liệu đầu vào")
    up_dtm = st.file_uploader(
        "File tọa độ địa hình (.xlsx, .csv) *",
        type=["xlsx", "xlsm", "csv"],
        help="Bắt buộc có các cột: Point, Easting, Northing, Z_existing, Z_design (tùy chọn: Organic, Mud)"
    )
    up_ranh = st.file_uploader(
        "File ranh giới khu đất (.csv - tùy chọn)",
        type=["csv"]
    )
    up_tin = st.file_uploader(
        "File lưới tam giác TIN (.csv - tùy chọn)",
        type=["csv"]
    )

    st.divider()
    st.header("2. Tham số tính toán")
    he_so_k = st.number_input(
        "Hệ số đầm chặt K",
        min_value=0.50,
        max_value=2.00,
        value=1.00,
        step=0.05,
        format="%.2f"
    )
    tuy_chinh_mc = st.checkbox("Tùy chỉnh vị trí mặt cắt dọc", value=False)
    mc_n_nhap = st.number_input("Tọa độ N mặt cắt ngang (m)", value=2070.0) if tuy_chinh_mc else None
    mc_e_nhap = st.number_input("Tọa độ E mặt cắt dọc (m)", value=1020.0) if tuy_chinh_mc else None

# --- XỬ LÝ FILE ĐẦU VÀO (DÙNG FILE UPLOAD HOẶC FILE MẪU MẶC ĐỊNH) ---
temp_files = []

def luu_file_tam(uploaded_file):
    suffix = os.path.splitext(uploaded_file.name)[1]
    tf = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tf.write(uploaded_file.getvalue())
    tf.close()
    temp_files.append(tf.name)
    return tf.name

try:
    # Xác định đường dẫn file DTM
    if up_dtm is not None:
        p_dtm = luu_file_tam(up_dtm)
        ten_nguon = up_dtm.name
    else:
        p_dtm = sn.tim_file(sn.FILE_MAC_DINH)
        ten_nguon = f"{sn.FILE_MAC_DINH} (Dữ liệu mẫu mặc định)"

    if p_dtm is None:
        st.warning("👈 Vui lòng tải lên file dữ liệu địa hình (.xlsx hoặc .csv) ở thanh bên trái để bắt đầu.")
        st.stop()

    st.info(f"📂 Đang tính toán trên bộ dữ liệu: **{ten_nguon}**")

    # Đọc dữ liệu điểm
    d = sn.doc_diem(p_dtm)
    x, y, zt, zk, hc, bun = d["x"], d["y"], d["zt"], d["zk"], d["hc"], d["bun"]
    zs = zt - hc - bun
    id_idx = {int(v): i for i, v in enumerate(d["id"])}

    # Xử lý lưới tam giác TIN
    T = None
    if up_tin is not None:
        p_tin = luu_file_tam(up_tin)
        T = sn.doc_tam_giac(p_tin, id_idx)
    else:
        p_tin_mac_dinh = sn.tim_file(sn.FILE_TAM_GIAC)
        if p_tin_mac_dinh and up_dtm is None:
            T = sn.doc_tam_giac(p_tin_mac_dinh, id_idx)
        elif sn.la_xlsx(p_dtm):
            T = sn.doc_tam_giac(p_dtm, id_idx)

    if T is None:
        T = mtri.Triangulation(x, y).triangles
        loai_luoi = "Delaunay tự động"
    else:
        loai_luoi = "Lưới TIN từ file đầu vào"

    # Xử lý ranh giới khu đất
    ranh = None
    trong = np.ones(len(T), bool)
    p_ranh = luu_file_tam(up_ranh) if up_ranh else (sn.tim_file(sn.FILE_RANH) if up_dtm is None else None)
    if p_ranh:
        rr = [[sn.so_hoc(c) for c in r[:2]] for r in sn.doc_bang(p_ranh)]
        rr = np.array([r for r in rr if None not in r])
        tam = np.column_stack([x[T].mean(axis=1), y[T].mean(axis=1)])
        tr = Path(rr).contains_points(tam)
        if tr.any():
            ranh, trong = rr, tr

    # --- TÍNH TOÁN KHỐI LƯỢNG ---
    dz_tn, dz_sau = zk - zt, zk - zs
    tn = sn.tinh_khoi_luong(x, y, dz_tn, T, trong)
    sau = sn.tinh_khoi_luong(x, y, dz_sau, T, trong)
    v_hc = sn.khoi_luong_lop(x, y, hc, T, trong)
    v_bun = sn.khoi_luong_lop(x, y, bun, T, trong)
    dien_tich = float(sn.dien_tich_tam_giac(x, y, T)[trong].sum())

    v_dao, v_dap, s_dao, s_dap = sau
    chenh = v_dao - v_dap * he_so_k
    if abs(chenh) < 0.5:
        ket_luan = "Cân bằng đào đắp"
    elif chenh > 0:
        ket_luan = f"Thừa đất tốt: {sn.so(chenh)} m³ (K = {he_so_k:g})"
    else:
        ket_luan = f"Thiếu đất: cần bổ sung {sn.so(-chenh)} m³ (K = {he_so_k:g})"

    # --- HIỂN THỊ CHỈ SỐ TỔNG QUAN (KPI) ---
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Diện tích san nền", f"{sn.so(dien_tich, 2)} m²", f"{int(trong.sum())} tam giác ({loai_luoi})")
    col2.metric("Khối lượng ĐÀO (sau bóc)", f"{sn.so(v_dao, 2)} m³", f"Diện tích: {sn.so(s_dao, 2)} m²", delta_color="inverse")
    col3.metric("Khối lượng ĐẮP (sau bóc)", f"{sn.so(v_dap, 2)} m³", f"Diện tích: {sn.so(s_dap, 2)} m²")
    col4.metric("Tổng bóc bỏ (HC + Bùn)", f"{sn.so(v_hc + v_bun, 2)} m³", f"HC: {sn.so(v_hc)} | Bùn: {sn.so(v_bun)}", delta_color="off")

    st.success(f"**ĐÁNH GIÁ CÂN BẰNG ĐẤT:** {ket_luan}")

    # --- CHIA TAB HIỂN THỊ TRỰC QUAN ---
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "📊 Bảng tổng hợp số liệu",
        "🗺️ Bản đồ chênh cao & Biểu đồ",
        "📈 Mặt cắt địa hình",
        "🧊 Mô hình 3D",
        "🟫 Bản đồ chiều dày lớp bóc"
    ])

    sn.dat_kieu()
    thu_muc_tam = tempfile.mkdtemp()

    with tab1:
        bang_kq = pd.DataFrame([
            ["Số điểm đo / Số tam giác tính toán", f"{len(x)} / {int(trong.sum())}", "điểm / tam giác"],
            ["Diện tích khu đất san nền", round(dien_tich, 2), "m²"],
            ["Đào trên mặt tự nhiên (chưa bóc lớp)", round(tn[0], 2), "m³"],
            ["Đắp trên mặt tự nhiên (chưa bóc lớp)", round(tn[1], 2), "m³"],
            ["Khối lượng bóc lớp hữu cơ", round(v_hc, 2), "m³"],
            ["Khối lượng bóc lớp bùn yếu", round(v_bun, 2), "m³"],
            ["Tổng khối lượng đất bóc bỏ", round(v_hc + v_bun, 2), "m³"],
            ["Khối lượng ĐÀO (trên mặt sau bóc)", round(v_dao, 2), "m³"],
            ["Khối lượng ĐẮP (trên mặt sau bóc)", round(v_dap, 2), "m³"],
            ["Chênh lệch Đào − Đắp (sau bóc)", round(v_dao - v_dap, 2), "m³"],
            ["Diện tích vùng đào", round(s_dao, 2), "m²"],
            ["Diện tích vùng đắp", round(s_dap, 2), "m²"],
            ["Hệ số đầm chặt K", he_so_k, "–"],
            ["Kết luận cân bằng đất", ket_luan, "–"]
        ], columns=["Chỉ tiêu tính toán", "Giá trị", "Đơn vị"])

        st.dataframe(bang_kq, use_container_width=True, hide_index=True)

        # Nút tải file CSV kết quả
        csv_bytes = bang_kq.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
        st.download_button(
            label="📥 Tải bảng kết quả (.CSV)",
            data=csv_bytes,
            file_name="ket_qua_khoi_luong.csv",
            mime="text/csv"
        )

    with tab2:
        fig1 = sn.ve_ban_do_va_cot(
            x, y, zs, dz_sau, T, trong, ranh, sau, v_hc, v_bun, ket_luan,
            os.path.join(thu_muc_tam, "01.png")
        )
        st.pyplot(fig1)

    with tab3:
        i_max = int(np.argmax(bun)) if bun.max() > 0 else None
        n0 = mc_n_nhap if mc_n_nhap is not None else (y[i_max] if i_max is not None else (y.min() + y.max()) / 2)
        e0 = mc_e_nhap if mc_e_nhap is not None else (x[i_max] if i_max is not None else (x.min() + x.max()) / 2)
        fig2 = sn.ve_mat_cat(
            x, y, zt, zs, zk, ranh, T, n0, e0,
            os.path.join(thu_muc_tam, "02.png")
        )
        st.pyplot(fig2)

    with tab4:
        fig3 = sn.ve_3d(
            x, y, zt, zs, zk, dz_sau, T, trong,
            os.path.join(thu_muc_tam, "03.png")
        )
        st.pyplot(fig3)

    with tab5:
        fig4 = sn.ve_chieu_day(
            x, y, hc, bun, T, trong, ranh, v_hc, v_bun, dien_tich,
            os.path.join(thu_muc_tam, "04.png")
        )
        st.pyplot(fig4)

    plt.close("all")

except SystemExit as err:
    st.error(f"Lỗi dữ liệu đầu vào: {err}")
except Exception as ex:
    st.error(f"Đã xảy ra lỗi khi xử lý: {ex}")
finally:
    for f in temp_files:
        if os.path.exists(f):
            os.remove(f)
