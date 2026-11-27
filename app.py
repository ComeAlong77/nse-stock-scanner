import os
import time
import requests
import pandas as pd
import streamlit as st
from datetime import datetime, timedelta

st.set_page_config(page_title="NSE Pro Stock Scanner", layout="wide")
st.title("📈 NSE Pro Stock Scanner (Bhavcopy Edition)")

# ================= Sidebar Filters =================
st.sidebar.header("⚙️ Scanner Settings")
min_price = st.sidebar.number_input("Minimum Stock Price (Rs.)", min_value=1, value=20)
min_vol = st.sidebar.number_input("Minimum Today Volume", min_value=1000, value=50000, step=10000)
max_candle_size = st.sidebar.slider("Max Candle Size (%) [For Tab 1 & 2]", 0.5, 6.0, 2.5, 0.5)
max_range_pct = st.sidebar.slider("Max Rangebound % [For Tab 3]", 3.0, 15.0, 8.0, 0.5)

def is_etf_symbol(symbol):
    etf_keywords = ('ETF', 'BEES', 'LIQUID', 'LIQID', 'GOLD', 'SILVER', 'NIFTY', 'SENSEX', 'BANKEX', 'CASE', 'ADD', 'IETF', 'GILT')
    return any(symbol.endswith(kw) or kw in symbol for kw in etf_keywords)

def clean_df(df):
    df.columns = df.columns.str.strip()
    df['SYMBOL'] = df['SYMBOL'].str.strip()
    df['SERIES'] = df['SERIES'].str.strip()
    df = df[(df['SERIES'] == 'EQ') & (~df['SYMBOL'].apply(is_etf_symbol))].copy()
    
    for col in ['OPEN_PRICE', 'HIGH_PRICE', 'LOW_PRICE', 'CLOSE_PRICE', 'TTL_TRD_QNTY', 'DELIV_PER']:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')
            
    if 'DATE1' in df.columns:
        df['DATE1'] = pd.to_datetime(df['DATE1'].str.strip(), errors='coerce')
    return df

def get_signal(row):
    p_up = row['CLOSE_PRICE_TODAY'] > row['CLOSE_PRICE_YEST']
    p_dn = row['CLOSE_PRICE_TODAY'] < row['CLOSE_PRICE_YEST']
    v_hi = row['TTL_TRD_QNTY_TODAY'] > row['TTL_TRD_QNTY_YEST']
    if p_up and v_hi: return "Strong Bullish"
    if p_dn and v_hi: return "Strong Bearish"
    if p_up and not v_hi: return "Weak Bullish"
    return "Profit Booking"

# ================= Data Input Section =================
st.info("💡 **नोट:** NSE क्लाउड सर्वर को ब्लॉक करता है, इसलिए अपने कंप्यूटर के `bhavcopy_history` फोल्डर से **2 या ज़्यादा Bhavcopy CSV फाइलें** नीचे एक साथ अपलोड करें:")

uploaded_files = st.file_uploader(
    "Upload Bhavcopy CSV Files (Select 2 files for Daily Scan, or 10+ files for Rangebound Scan)", 
    type=["csv"], 
    accept_multiple_files=True
)

if uploaded_files and len(uploaded_files) >= 2:
    all_dfs = []
    for file in uploaded_files:
        try:
            temp_df = pd.read_csv(file)
            cleaned = clean_df(temp_df)
            all_dfs.append(cleaned)
        except Exception as e:
            st.warning(f"Skipped {file.name}: {e}")

    # Sort files by DATE1
    combined_df = pd.concat(all_dfs, ignore_index=True).dropna(subset=['DATE1'])
    unique_dates = sorted(combined_df['DATE1'].unique())

    if len(unique_dates) < 2:
        st.error("कृपया कम से कम 2 अलग-अलग तारीखों की Bhavcopy फाइलें चुनें।")
    else:
        yest_date = unique_dates[-2]
        today_date = unique_dates[-1]
        st.success(f"✅ डेटा लोड हो गया! कुल दिन: **{len(unique_dates)}** | तुलना: **{pd.to_datetime(yest_date).strftime('%d-%b-%Y')}** बनाम **{pd.to_datetime(today_date).strftime('%d-%b-%Y')}**")

        df_yest = combined_df[combined_df['DATE1'] == yest_date]
        df_today = combined_df[combined_df['DATE1'] == today_date]

        merged = pd.merge(df_today, df_yest, on='SYMBOL', suffixes=('_TODAY', '_YEST'))
        merged = merged[(merged['TTL_TRD_QNTY_YEST'] > 0) & (merged['CLOSE_PRICE_TODAY'] >= min_price) & (merged['TTL_TRD_QNTY_TODAY'] >= min_vol)].copy()
        merged['Candle_Size_%'] = (((merged['HIGH_PRICE_TODAY'] - merged['LOW_PRICE_TODAY']) / merged['CLOSE_PRICE_TODAY']) * 100).round(2)
        merged['Vol_Mult(x)'] = (merged['TTL_TRD_QNTY_TODAY'] / merged['TTL_TRD_QNTY_YEST']).round(2)
        merged['Chg_%'] = (((merged['CLOSE_PRICE_TODAY'] - merged['CLOSE_PRICE_YEST']) / merged['CLOSE_PRICE_YEST']) * 100).round(2)
        merged['Signal'] = merged.apply(get_signal, axis=1)

        # Create 3 Tabs for all 3 Scanners
        tab1, tab2, tab3 = st.tabs([
            "🔥 1. 2x Volume + Small Candle", 
            "🕯️ 2. Bullish Engulfing + 2x Vol", 
            "📦 3. Rangebound Stocks"
        ])

        # --- TAB 1: 2x Volume + Small Candle ---
        with tab1:
            t1_df = merged[(merged['Vol_Mult(x)'] >= 2.0) & (merged['Candle_Size_%'] <= max_candle_size)].copy()
            t1_df = t1_df[['SYMBOL', 'Signal', 'CLOSE_PRICE_TODAY', 'Chg_%', 'Candle_Size_%', 'Vol_Mult(x)', 'DELIV_PER_TODAY']].sort_values(by='Vol_Mult(x)', ascending=False)
            t1_df.columns = ['Stock', 'Signal', 'Close', 'Chg_%', 'Candle_%', 'Vol_Mult(x)', 'Delivery_%']
            st.write(f"**कुल स्टॉक्स मिले: {len(t1_df)}**")
            st.dataframe(t1_df, use_container_width=True)
            st.download_button("📥 Download Tab 1 CSV", t1_df.to_csv(index=False).encode('utf-8'), "2x_Vol_Small_Candle.csv", "text/csv")

        # --- TAB 2: Bullish Engulfing + 2x Vol + Small Candle ---
        with tab2:
            c1 = merged['CLOSE_PRICE_YEST'] < merged['OPEN_PRICE_YEST']
            c2 = (merged['CLOSE_PRICE_TODAY'] > merged['OPEN_PRICE_TODAY']) & (merged['CLOSE_PRICE_TODAY'] > merged['OPEN_PRICE_YEST'])
            c3 = merged['Vol_Mult(x)'] >= 2.0
            c4 = merged['Candle_Size_%'] <= max_candle_size
            t2_df = merged[c1 & c2 & c3 & c4].copy()
            t2_df = t2_df[['SYMBOL', 'OPEN_PRICE_YEST', 'CLOSE_PRICE_YEST', 'OPEN_PRICE_TODAY', 'CLOSE_PRICE_TODAY', 'Chg_%', 'Candle_Size_%', 'Vol_Mult(x)', 'DELIV_PER_TODAY']].sort_values(by='Vol_Mult(x)', ascending=False)
            t2_df.columns = ['Stock', 'Prev_Open', 'Prev_Close', 'Today_Open', 'Today_Close', 'Chg_%', 'Candle_%', 'Vol_Mult(x)', 'Delivery_%']
            st.write(f"**कुल स्टॉक्स मिले: {len(t2_df)}**")
            st.dataframe(t2_df, use_container_width=True)
            st.download_button("📥 Download Tab 2 CSV", t2_df.to_csv(index=False).encode('utf-8'), "Bullish_Engulfing_2xVol.csv", "text/csv")

        # --- TAB 3: Rangebound Stocks ---
        with tab3:
            if len(unique_dates) < 5:
                st.warning("Rangebound स्कैन के लिए कम से कम 10-15 दिनों की फाइलें एक साथ अपलोड करें।")
            else:
                rb_list = []
                combined_sorted = combined_df.sort_values(by=['SYMBOL', 'DATE1'])
                for sym, grp in combined_sorted.groupby('SYMBOL'):
                    if len(grp) < 5:
                        continue
                    p_high = grp['HIGH_PRICE'].max()
                    p_low = grp['LOW_PRICE'].min()
                    l_close = grp['CLOSE_PRICE'].iloc[-1]
                    l_vol = grp['TTL_TRD_QNTY'].iloc[-1]
                    p_vol = grp['TTL_TRD_QNTY'].iloc[-2]
                    if p_low <= 0 or l_close < min_price or l_vol < min_vol:
                        continue
                    rng_pct = round(((p_high - p_low) / p_low) * 100, 2)
                    if rng_pct <= max_range_pct:
                        rb_list.append({
                            'Stock': sym,
                            'Days': len(grp),
                            'Low': p_low,
                            'High': p_high,
                            'Range_%': rng_pct,
                            'Latest_Close': l_close,
                            'Vol_Mult(x)': round(l_vol / p_vol, 2) if p_vol > 0 else 0
                        })
                t3_df = pd.DataFrame(rb_list).sort_values(by='Range_%', ascending=True) if rb_list else pd.DataFrame()
                st.write(f"**कुल Rangebound स्टॉक्स मिले: {len(t3_df)}**")
                st.dataframe(t3_df, use_container_width=True)
                if not t3_df.empty:
                    st.download_button("📥 Download Tab 3 CSV", t3_df.to_csv(index=False).encode('utf-8'), "Rangebound_Stocks.csv", "text/csv")
