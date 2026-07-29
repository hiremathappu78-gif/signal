import json
import os
import sqlite3
from pathlib import Path
from datetime import datetime
from email.message import EmailMessage
import smtplib

import pandas as pd
import streamlit as st
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas


OWNER_REGISTRY = {
    "CA-1TTF879": {"phone": "+91-98765-43210", "address": "12 MG Road, Bengaluru"},
    "NY-7TCE582": {"phone": "+91-99887-55441", "address": "45 Brigade Road, Bengaluru"},
    "NY-6FAZ863": {"phone": "+91-90909-11223", "address": "88 Residency Road, Hyderabad"},
    "OH-9QMY757": {"phone": "+91-98234-88990", "address": "4th Cross, Pune"},
    "GA-5XBB424": {"phone": "+91-98712-66441", "address": "22 Park Street, Kolkata"},
    "OH-9TFW699": {"phone": "+91-97654-12345", "address": "7 Janpath Lane, Delhi"},
    "OH-6ZQY259": {"phone": "+91-96432-11000", "address": "33 Salai, Chennai"},
    "TX-9ASP784": {"phone": "+91-95555-44444", "address": "19 Lotus Colony, Jaipur"},
    "NC-7ZZV129": {"phone": "+91-94444-22222", "address": "56 Nehru Nagar, Ahmedabad"},
    "IL-4FYI707": {"phone": "+91-93333-77777", "address": "2 Main Road, Lucknow"},
    "PA-6HHN886": {"phone": "+91-92222-33333", "address": "71 Gulmohar Lane, Mumbai"},
    "OH-3HAU345": {"phone": "+91-91111-99999", "address": "18 River View, Kochi"},
}


st.set_page_config(
    page_title="Traffic Rule Violation Dashboard",
    page_icon="🚦",
    layout="wide",
)

ADMIN_USERNAME = os.getenv("TRAFFIC_ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("TRAFFIC_ADMIN_PASSWORD", "traffic@123")
DELIVERY_LOG_PATH = Path(__file__).resolve().parent / "logs" / "notice_delivery.jsonl"


def calculate_fine(row: pd.Series) -> int:
    violation = str(row.get("violation_type", "")).upper()
    speed = float(row.get("speed_mph", 0) or 0)
    has_no_helmet = "NO_HELMET" in violation
    red_light = "RED_LIGHT" in violation

    fine = 0
    if red_light:
        fine += 3000
    if has_no_helmet:
        fine += 1500
    if speed >= 60:
        fine += 5000
    elif speed >= 45:
        fine += 2500
    elif speed >= 35:
        fine += 1000

    if red_light and has_no_helmet:
        fine += 1000

    return fine


def get_image_path(row: pd.Series) -> Path | None:
    image_candidates = [
        Path(__file__).resolve().parent / "sample_dashboard.png",
        Path(__file__).resolve().parent / "sample_camera_frame.png",
    ]
    for path in image_candidates:
        if path.exists():
            return path
    return None


def lookup_owner_info(plate: str) -> dict:
    plate = plate.strip().upper()
    return OWNER_REGISTRY.get(plate, {"phone": "Not available", "address": "Not available"})


def resolve_plate_owner_details(plate: str) -> dict:
    normalized_plate = (plate or "").strip().upper()
    owner_info = lookup_owner_info(normalized_plate)
    return {
        "plate": normalized_plate,
        "phone": owner_info.get("phone", "Not available"),
        "address": owner_info.get("address", "Not available"),
        "found": normalized_plate in OWNER_REGISTRY,
    }


def generate_fine_notice(row: pd.Series) -> str:
    plate = str(row.get("license_plate", "UNKNOWN")).upper()
    owner = lookup_owner_info(plate)
    violation = str(row.get("violation_type", "UNKNOWN"))
    fine = int(row.get("fine_amount", 0) or 0)
    timestamp = pd.to_datetime(row.get("timestamp"), utc=True).strftime("%Y-%m-%d %H:%M:%S UTC") if pd.notna(row.get("timestamp")) else "N/A"

    notice = f"""TRAFFIC VIOLATION FINE NOTICE
Date: {timestamp}
Plate Number: {plate}
Violation: {violation}
Fine Amount: ₹{fine:,}
Owner Phone: {owner['phone']}
Owner Address: {owner['address']}

This notice is issued for violation of traffic rules. Please pay the fine within the stipulated time.
"""
    return notice


def save_notice_to_db(plate: str, phone: str, address: str, violation: str, fine_amount: int, notice_text: str, db_path: Path | None = None) -> int:
    db_file = db_path or Path(__file__).resolve().parent / "notices.db"
    conn = sqlite3.connect(db_file)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS notices (id INTEGER PRIMARY KEY AUTOINCREMENT, plate TEXT, phone TEXT, address TEXT, violation TEXT, fine_amount INTEGER, notice_text TEXT)"
    )
    cursor = conn.execute(
        "INSERT INTO notices (plate, phone, address, violation, fine_amount, notice_text) VALUES (?, ?, ?, ?, ?, ?)",
        (plate, phone, address, violation, fine_amount, notice_text),
    )
    conn.commit()
    conn.close()
    return int(cursor.lastrowid)


def get_saved_notices(db_path: Path | None = None) -> list[dict]:
    db_file = db_path or Path(__file__).resolve().parent / "notices.db"
    conn = sqlite3.connect(db_file)
    rows = conn.execute("SELECT id, plate, phone, address, violation, fine_amount, notice_text FROM notices ORDER BY id DESC").fetchall()
    conn.close()
    return [
        {"id": row[0], "plate": row[1], "phone": row[2], "address": row[3], "violation": row[4], "fine_amount": row[5], "notice_text": row[6]}
        for row in rows
    ]


def generate_notice_pdf(notice_text: str, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(output_path), pagesize=letter)
    c.setFont("Helvetica-Bold", 18)
    c.setFillColor(colors.HexColor("#0B3D91"))
    c.rect(40, 740, 515, 60, fill=True, stroke=False)
    c.setFillColor(colors.white)
    c.drawString(60, 760, "TRAFFIC ENFORCEMENT DEPARTMENT")
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(60, 710, "Official Fine Notice")
    c.setFont("Helvetica", 11)
    c.drawString(60, 690, "Government Traffic Safety Division")
    c.setStrokeColor(colors.HexColor("#D4AF37"))
    c.line(60, 675, 540, 675)

    y = 645
    for line in notice_text.splitlines():
        c.drawString(60, y, line)
        y -= 15
        if y < 70:
            c.showPage()
            c.setFont("Helvetica", 11)
            y = 760
    c.save()


def log_notice_delivery(channel: str, recipient: str, plate: str, fine_amount: int, status: str, detail: str) -> None:
    DELIVERY_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "channel": channel,
        "recipient": recipient,
        "plate": plate,
        "fine_amount": fine_amount,
        "status": status,
        "detail": detail,
    }
    with DELIVERY_LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")


def send_notice_delivery(notice_text: str, channel: str, recipient: str, plate: str, fine_amount: int) -> str:
    if channel == "email":
        smtp_host = os.getenv("SMTP_HOST")
        smtp_port = os.getenv("SMTP_PORT")
        smtp_user = os.getenv("SMTP_USERNAME")
        smtp_password = os.getenv("SMTP_PASSWORD")

        if smtp_host and smtp_port and smtp_user and smtp_password:
            try:
                msg = EmailMessage()
                msg["Subject"] = f"Traffic Fine Notice for {plate}"
                msg["From"] = smtp_user
                msg["To"] = recipient
                msg.set_content(notice_text)
                with smtplib.SMTP(smtp_host, int(smtp_port)) as server:
                    server.starttls()
                    server.login(smtp_user, smtp_password)
                    server.send_message(msg)
                log_notice_delivery(channel, recipient, plate, fine_amount, "sent", "email delivered")
                return "Email sent successfully."
            except Exception as exc:
                log_notice_delivery(channel, recipient, plate, fine_amount, "failed", str(exc))
                return f"Email delivery failed: {exc}"

        log_notice_delivery(channel, recipient, plate, fine_amount, "queued_demo", "SMTP not configured; saved as demo queue")
        return "Email queued in demo mode because SMTP settings are not configured."

    log_notice_delivery(channel, recipient, plate, fine_amount, "queued_demo", "SMS queued in demo mode")
    return "SMS queued in demo mode."


def authenticate_admin(username: str, password: str) -> bool:
    normalized_username = (username or "").strip().lower()
    normalized_password = (password or "").strip()
    return normalized_username == ADMIN_USERNAME.lower() and normalized_password == ADMIN_PASSWORD


def render_admin_login() -> bool:
    if "admin_authenticated" not in st.session_state:
        st.session_state.admin_authenticated = False

    if st.session_state.admin_authenticated:
        return True

    st.markdown(
        """
        <style>
        .stApp { background: linear-gradient(135deg, #07111f 0%, #153a65 100%); }
        .block-container { padding-top: 1rem; }
        .login-shell { min-height: 84vh; display: flex; align-items: center; justify-content: center; }
        .login-card {
            background: rgba(255,255,255,0.97);
            border-radius: 24px;
            padding: 2rem 2.2rem;
            box-shadow: 0 18px 45px rgba(0,0,0,0.28);
            border: 1px solid rgba(255,255,255,0.35);
            width: 100%;
            max-width: 460px;
            margin: 0 auto;
        }
        .login-badge {
            display: inline-block;
            background: linear-gradient(90deg, #0b3d91, #1f6fff);
            color: white;
            font-size: 0.8rem;
            font-weight: 700;
            letter-spacing: 0.12em;
            text-transform: uppercase;
            padding: 0.35rem 0.8rem;
            border-radius: 999px;
            margin-bottom: 0.8rem;
        }
        .login-title {
            font-size: 2rem;
            font-weight: 800;
            color: #0b3d91;
            margin-bottom: 0.35rem;
        }
        .login-subtitle {
            color: #51627b;
            margin-bottom: 1.1rem;
            line-height: 1.5;
        }
        .login-hint {
            margin-top: 0.6rem;
            font-size: 0.9rem;
            color: #5d6b7d;
        }
        .stButton > button {
            width: 100%;
            border-radius: 999px;
            border: none;
            background: linear-gradient(90deg, #0b3d91, #1f6fff);
            color: white;
            font-weight: 700;
            padding: 0.65rem 1rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("<div class=\"login-shell\">", unsafe_allow_html=True)
    left, middle, right = st.columns([1, 2, 1])
    with middle:
        st.markdown("<div class=\"login-card\">", unsafe_allow_html=True)
        st.markdown("<div class=\"login-badge\">Secure access</div>", unsafe_allow_html=True)
        st.markdown("<div class=\"login-title\">Traffic Enforcement Console</div>", unsafe_allow_html=True)
        st.markdown(
            "<div class=\"login-subtitle\">Authorized officers can review violations, fines, and evidence in one secure workspace.</div>",
            unsafe_allow_html=True,
        )

        with st.form("admin_login_form"):
            username = st.text_input("Username", placeholder="Enter admin username")
            password = st.text_input("Password", type="password", placeholder="Enter password")
            login_clicked = st.form_submit_button("Access Dashboard")

            if login_clicked:
                if authenticate_admin(username, password):
                    st.session_state.admin_authenticated = True
                    st.success("Authenticated")
                    st.markdown("</div>", unsafe_allow_html=True)
                    return True
                st.error("Invalid credentials")

        st.markdown("<div class=\"login-hint\">Demo credentials: admin / traffic@123</div>", unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("</div>", unsafe_allow_html=True)
    return False


@st.cache_data(show_spinner=False)
def load_violation_data() -> pd.DataFrame:
    data_path = Path(__file__).resolve().parent / "logs" / "traffic_violations.jsonl"
    rows = []

    if not data_path.exists():
        st.error(f"Violation log not found at {data_path}")
        st.stop()

    with data_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))

    if not rows:
        st.warning("No violation records were found.")
        st.stop()

    df = pd.DataFrame(rows)
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
        df = df.sort_values("timestamp", ascending=False).reset_index(drop=True)

    df["violation_type"] = df["violation_type"].fillna("UNKNOWN")
    df["lane_id"] = df["lane_id"].fillna("UNKNOWN")
    df["vehicle_class"] = df["vehicle_class"].fillna("UNKNOWN")
    df["license_plate"] = df["license_plate"].fillna("UNKNOWN")
    df["helmet_worn"] = df.get("helmet_worn", pd.Series([None] * len(df)))
    df["has_no_helmet"] = df["violation_type"].str.contains("NO_HELMET", case=False, na=False)
    df["severity"] = df["has_no_helmet"].map({True: "High", False: "Medium"})
    df["fine_amount"] = df.apply(calculate_fine, axis=1)
    return df


def build_dashboard(df: pd.DataFrame) -> None:
    st.markdown(
        """
        <style>
        .stApp { background: linear-gradient(135deg, #07101f 0%, #12243f 100%); }
        .block-container { padding-top: 1.0rem; padding-bottom: 2rem; }
        div[data-testid="stMetric"] { background: linear-gradient(135deg, rgba(10,26,54,0.95), rgba(21,51,92,0.95)); border: 1px solid rgba(255,255,255,0.12); border-radius: 14px; padding: 12px 14px; box-shadow: 0 8px 24px rgba(0,0,0,0.25); }
        div[data-testid="stMetricLabel"] { color: #9ec5ff; font-weight: 600; }
        div[data-testid="stMetricValue"] { color: #ffffff; font-size: 1.2rem; }
        .stTextInput > div > div > input, .stSelectbox > div > div > div, .stTextArea > div > textarea { background: rgba(255,255,255,0.96); border-radius: 8px; }
        section[data-testid="stSidebar"] { background: rgba(6,15,30,0.95); }
        </style>
        """,
        unsafe_allow_html=True,
    )

    if not render_admin_login():
        st.stop()

    st.title("🚦 Traffic Enforcement Control Center")
    st.caption("A real-world style operations dashboard for rapid review of traffic violations, offender lookup, and automated fine processing.")

    with st.sidebar:
        st.header("🔎 Filter Violations")
        lane_filter = st.selectbox("Lane", ["All"] + sorted(df["lane_id"].dropna().unique().tolist()))
        violation_filter = st.selectbox("Violation Type", ["All"] + sorted(df["violation_type"].dropna().unique().tolist()))
        vehicle_filter = st.selectbox("Vehicle Type", ["All"] + sorted(df["vehicle_class"].dropna().unique().tolist()))
        severity_filter = st.selectbox("Severity", ["All", "High", "Medium"])
        plate_search = st.text_input("Search Plate Number")

        st.markdown("---")
        st.subheader("⚖️ Fine Rule Guide")
        st.write("- Red-light running: ₹3000")
        st.write("- No helmet: ₹1500")
        st.write("- Speed 45+ mph: ₹2500")
        st.write("- Speed 60+ mph: ₹5000")
        st.write("- Combined severe cases: +₹1000")

        if st.sidebar.button("Logout"):
            st.session_state.admin_authenticated = False
            st.experimental_rerun()

    filtered = df.copy()
    if lane_filter != "All":
        filtered = filtered[filtered["lane_id"] == lane_filter]
    if violation_filter != "All":
        filtered = filtered[filtered["violation_type"] == violation_filter]
    if vehicle_filter != "All":
        filtered = filtered[filtered["vehicle_class"] == vehicle_filter]
    if severity_filter != "All":
        filtered = filtered[filtered["severity"] == severity_filter]
    if plate_search:
        filtered = filtered[filtered["license_plate"].str.contains(plate_search.upper(), case=False, na=False)]

    total = len(filtered)
    severe_cases = int(filtered["has_no_helmet"].sum())
    top_lane = filtered["lane_id"].mode().iloc[0] if not filtered.empty else "N/A"
    avg_speed = round(float(filtered["speed_mph"].mean()), 1) if not filtered.empty else 0.0
    total_fines = int(filtered["fine_amount"].sum()) if not filtered.empty else 0

    st.success("This console is designed for fast, professional enforcement decisions, showing the most critical incidents first.")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Violations", f"{total}")
    col2.metric("Severe Cases", f"{severe_cases}")
    col3.metric("Top Lane", top_lane)
    col4.metric("Est. Fine Value", f"₹{total_fines:,}")

    chart_col1, chart_col2 = st.columns(2)
    with chart_col1:
        lane_counts = filtered["lane_id"].value_counts().reset_index()
        lane_counts.columns = ["Lane", "Violations"]
        st.subheader("Violations by Lane")
        st.bar_chart(lane_counts.set_index("Lane"), use_container_width=True)

    with chart_col2:
        violation_counts = filtered["violation_type"].value_counts().reset_index()
        violation_counts.columns = ["Violation Type", "Count"]
        st.subheader("Violation Breakdown")
        st.bar_chart(violation_counts.set_index("Violation Type"), use_container_width=True)

    st.subheader("🧾 Live Violation Queue")
    display_df = filtered[["timestamp", "lane_id", "violation_type", "license_plate", "vehicle_class", "speed_mph", "helmet_worn", "severity", "fine_amount"]].copy()
    display_df["timestamp"] = display_df["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S UTC")
    display_df.columns = [
        "Time",
        "Lane",
        "Violation",
        "Plate Number",
        "Vehicle Type",
        "Speed (mph)",
        "Helmet Worn",
        "Severity",
        "Fine (₹)",
    ]
    display_df = display_df.head(50)
    st.dataframe(display_df, use_container_width=True, hide_index=True)

    st.subheader("📸 Evidence Snapshot")
    image_path = get_image_path(filtered.iloc[0]) if not filtered.empty else None
    if image_path is not None:
        st.image(str(image_path), use_container_width=True, caption="Captured violation reference view")
    else:
        st.info("No reference image is available in the project folder.")

    if not filtered.empty:
        selected_plate = str(filtered.iloc[0]["license_plate"]).upper()
        if plate_search:
            selected_plate = str(plate_search).upper()

        owner_info = resolve_plate_owner_details(selected_plate)
        target_row = filtered[filtered["license_plate"].astype(str).str.upper() == selected_plate].iloc[0] if any(
            filtered["license_plate"].astype(str).str.upper() == selected_plate
        ) else filtered.iloc[0]

        st.subheader("📞 Owner Lookup & Fine Notice")
        lookup_col, details_col = st.columns([1, 2])
        with lookup_col:
            lookup_plate = st.text_input("Enter Plate Number", value=selected_plate, placeholder="e.g. CA-1TTF879")
        with details_col:
            if st.button("Lookup Owner Details"):
                owner_info = resolve_plate_owner_details(lookup_plate)
                st.session_state["lookup_plate"] = owner_info["plate"]

        if "lookup_plate" in st.session_state and st.session_state["lookup_plate"]:
            selected_plate = st.session_state["lookup_plate"]
            owner_info = resolve_plate_owner_details(selected_plate)
            target_row = filtered[filtered["license_plate"].astype(str).str.upper() == selected_plate].iloc[0] if any(
                filtered["license_plate"].astype(str).str.upper() == selected_plate
            ) else filtered.iloc[0]

        st.info(f"Plate: {selected_plate}")
        st.write(f"Owner Phone: {owner_info['phone']}")
        st.write(f"Owner Address: {owner_info['address']}")
        if owner_info["found"]:
            st.success("Owner record found for this plate.")
        else:
            st.warning("No matching owner record found. The notice can still be prepared, but delivery details are unavailable.")

        notice_text = generate_fine_notice(target_row)
        st.text_area("Fine Notice / SMS Preview", notice_text, height=220)
        col_a, col_b = st.columns(2)
        with col_a:
            st.download_button(
                label="Download Fine Notice",
                data=notice_text,
                file_name=f"fine_notice_{selected_plate}.txt",
                mime="text/plain",
            )
        with col_b:
            if st.button("Save Notice to Database"):
                save_notice_to_db(
                    plate=selected_plate,
                    phone=owner_info["phone"],
                    address=owner_info["address"],
                    violation=str(target_row["violation_type"]),
                    fine_amount=int(target_row["fine_amount"] or 0),
                    notice_text=notice_text,
                )
                st.success("Notice saved successfully.")

        email_address = st.text_input("Recipient Email (optional)", value="")
        col_sms, col_email = st.columns(2)
        with col_sms:
            if st.button("Send SMS Notice"):
                result = send_notice_delivery(notice_text, "sms", owner_info["phone"], selected_plate, int(target_row["fine_amount"] or 0))
                st.info(result)
        with col_email:
            if st.button("Send Email Notice"):
                recipient = email_address or os.getenv("DEFAULT_NOTICE_EMAIL", "traffic-demo@local")
                result = send_notice_delivery(notice_text, "email", recipient, selected_plate, int(target_row["fine_amount"] or 0))
                st.info(result)

        pdf_path = Path(__file__).resolve().parent / "exports" / f"fine_notice_{selected_plate}.pdf"
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        if st.button("Generate Printable PDF"):
            generate_notice_pdf(notice_text, pdf_path)
            st.success(f"PDF generated at {pdf_path}")
            with open(pdf_path, "rb") as fh:
                st.download_button("Download PDF", fh, file_name=pdf_path.name, mime="application/pdf")

    st.subheader("🔁 High-Risk Repeat Offenders")
    repeat_offenders = (
        filtered.groupby("license_plate")
        .agg(
            violations=("license_plate", "size"),
            last_seen=("timestamp", lambda s: s.max()),
            total_fine=("fine_amount", "sum"),
        )
        .reset_index()
        .sort_values(["violations", "total_fine"], ascending=[False, False])
        .head(10)
    )
    repeat_offenders["last_seen"] = repeat_offenders["last_seen"].dt.strftime("%Y-%m-%d %H:%M:%S UTC")
    repeat_offenders.columns = ["Plate Number", "Violations", "Last Seen", "Total Fine (₹)"]
    st.dataframe(repeat_offenders, use_container_width=True, hide_index=True)

    st.markdown("---")
    st.subheader("🗃️ Saved Fine Notices")
    saved_notices = get_saved_notices()
    if saved_notices:
        saved_df = pd.DataFrame(saved_notices)
        saved_df = saved_df[["id", "plate", "phone", "address", "violation", "fine_amount"]]
        st.dataframe(saved_df, use_container_width=True, hide_index=True)
    else:
        st.info("No notices have been saved yet.")

    st.caption(f"Dashboard powered by {len(df)} recorded violations from the traffic simulation logs.")


if __name__ == "__main__":
    data = load_violation_data()
    build_dashboard(data)
