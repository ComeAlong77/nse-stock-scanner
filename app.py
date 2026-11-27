import os
import time
import requests
import pandas as pd
import streamlit as st
from datetime import datetime, timedelta

# वेबसाइट का टाइटल और लेआउट
st.set_page_config(page_title="NSE Stock Scanner", layout="wide")
st.title("📈 NSE Bullish Engulfing + 2x Volume Scanner")
st.write("NSE Bhavcopy से अपने आप 2x वॉल्यूम और छोटी कैंडल वाले स्टॉक्स खोजें।")

# साइडबार में यूज़र के लिए कंट्रोल (Filters)
st.sidebar.header("⚙️ Scanner Filters")
max_candle_size = st.sidebar.slider("Max Candle Size (%)", min_value=1.0, max_value=6.0, value=2.5, step=0.5)
min_price = st.sidebar.number_input("Minimum Stock Price (Rs.)", min_value=1, value=20)
min_vol = st.sidebar.number_input("Minimum Today Volume", min_value=1000, value=50000, step=10000)

DATA_FOLDER = "bhavcopy_data"

def is_etf_symbol(symbol):
    etf_keywords = ('ETF', 'BEES', 'LIQUID', 'LIQID', 'GOLD', 'SILVER', 'NIFTY', 'SENSEX', 'BANKEX', 'CASE', 'ADD', 'IETF', 'GILT')
    return any(symbol.endswith(kw) or kw in symbol for kw in etf_keywords)

def fetch_latest_two_bhavcopies():
    """NSE से सबसे ताज़ा 2 कारोबारी दिनों की Bhavcopy डाउनलोड करता है"""
    if not os.path.exists(DATA_FOLDER):
        os.makedirs(DATA_FOLDER)

    session = requests.Session()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Referer": "https://nseindia.com"
    }
    session.headers.update(headers)
    try:
        session.get("https://nseindia.com", timeout=10)
    except Exception:
        pass

    downloaded_files = []
    today = datetime.now()

    for i in range(10):
        if len(downloaded_files) == 2:
            break
        target_date = today - timedelta(days=i)
        if target_date.weekday() >= 5:
            continue

        date_str = target_date.strftime("%d%m%Y")
        file_name = f"sec_bhavdata_full_{date_str}.csv"
        file_path = os.path.join(DATA_FOLDER, file_name)

        if os.path.exists(file_path):
            downloaded_files.append(file_path)
            continue

        url = f"https://nseindia.com{file_name}"
        try:
            res = session.get(url, timeout=15)
            if res.status_code == 200 and "SYMBOL" in res.text and "<html" not in res.text.lower():
                with open(file_path, "wb") as f:
                    f.write(res.content)
                downloaded_files.append(file_path)
        except Exception:
            pass
        time.sleep(0.5)

    return sorted(downloaded_files, key=lambda x: pd.to_datetime(os.path.basename(x).replace("sec_bhavdata_full_", "").replace(".csv", ""), format="%d%m%Y"))

def load_bhavcopy(file_path):
    df = pd.read_csv(file_path)
    df.columns = df.columns.str.strip()
    df['SYMBOL'] = df['SYMBOL'].str.strip()
    df['SERIES'] = df['SERIES'].str.strip()
    df = df[(df['SERIES'] == 'EQ') & (~df['SYMBOL'].apply(is_etf_symbol))].copy()
    
    for col in ['OPEN_PRICE', 'HIGH_PRICE', 'LOW_PRICE', 'CLOSE_PRICE', 'TTL_TRD_QNTY', 'DELIV_PER']:
        df[col] = pd.to_numeric(df[col], errors='coerce')
    return df[['SYMBOL', 'OPEN_PRICE', 'HIGH_PRICE', 'LOW_PRICE', 'CLOSE_PRICE', 'TTL_TRD_QNTY', 'DELIV_PER']]

# वेबसाइट पर मुख्य बटन
if st.button("🚀 Run Live Scanner"):
    with st.spinner("NSE से ताज़ा डेटा लाया जा रहा है और स्कैन हो रहा है..."):
        files = fetch_latest_two_bhavcopies()
        
        if len(files) < 2:
            st.error("NSE सर्वर से 2 दिनों का डेटा नहीं मिल पाया। कृपया थोड़ी देर बाद पुनः प्रयास करें।")
        else:
            st.success(f"डेटा लोड हुआ: **{os.path.basename(files[-2])}** और **{os.path.basename(files[-1])}**")
            df_yest = load_bhavcopy(files[-2])
            df_today = load_bhavcopy(files[-1])
            
            merged = pd.merge(df_today, df_yest, on='SYMBOL', suffixes=('_TODAY', '_YEST'))
            merged = merged[(merged['TTL_TRD_QNTY_YEST'] > 0) & (merged['CLOSE_PRICE_TODAY'] >= min_price) & (merged['TTL_TRD_QNTY_TODAY'] >= min_vol)].copy()
            merged['Candle_Size_%'] = (((merged['HIGH_PRICE_TODAY'] - merged['LOW_PRICE_TODAY']) / merged['CLOSE_PRICE_TODAY']) * 100).round(2)
            
            cond1 = merged['CLOSE_PRICE_YEST'] < merged['OPEN_PRICE_YEST']
            cond2 = (merged['CLOSE_PRICE_TODAY'] > merged['OPEN_PRICE_TODAY']) & (merged['CLOSE_PRICE_TODAY'] > merged['OPEN_PRICE_YEST'])
            cond3 = merged['TTL_TRD_QNTY_TODAY'] >= (merged['TTL_TRD_QNTY_YEST'] * 2)
            cond4 = merged['Candle_Size_%'] <= max_candle_size
            
            result = merged[cond1 & cond2 & cond3 & cond4].copy()
            
            if result.empty:
                st.warning("इन शर्तों पर आज कोई स्टॉक नहीं मिला। साइडबार से Max Candle Size (%) बढ़ाकर देखें।")
            else:
                result['Vol_Mult(x)'] = (result['TTL_TRD_QNTY_TODAY'] / result['TTL_TRD_QNTY_YEST']).round(2)
                result['Chg_%'] = (((result['CLOSE_PRICE_TODAY'] - result['CLOSE_PRICE_YEST']) / result['CLOSE_PRICE_YEST']) * 100).round(2)
                
                final_df = result[['SYMBOL', 'PREV_CLOSE' if 'PREV_CLOSE' in result else 'CLOSE_PRICE_YEST', 'CLOSE_PRICE_TODAY', 'Chg_%', 'Candle_Size_%', 'Vol_Mult(x)', 'DELIV_PER_TODAY']].sort_values(by='Vol_Mult(x)', ascending=False)
                final_df.columns = ['Stock', 'Prev_Close', 'Today_Close', 'Chg_%', 'Candle_Size_%', 'Vol_Mult(x)', 'Delivery_%']
                
                st.dataframe(final_df, use_container_width=True)
                
                # Excel/CSV डाउनलोड बटन
                csv_data = final_df.to_csv(index=False).encode('utf-8')
                st.download_button("📥 Download Report (CSV)", data=csv_data, file_name="NSE_Scanner_Report.csv", mime="text/csv")
