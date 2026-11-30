# Table Change Report

用來核對兩版 CSV／TSV 資料。不需要先排序，而是依指定的識別欄比對；可列出新增、刪除、更動的列及欄位，也可忽略指定數值欄的小幅差異。程式在本機跑，不需另外安裝套件或上傳資料。

## 在 Windows 試跑

解壓縮後，在有 `table_change_report.py` 的資料夾開啟 PowerShell。需要 Python 3.10 以上。

```powershell
py table_change_report.py examples/before.csv examples/after.csv --key run --key sample --tolerance score=0.005 --format html --output report.html
start report.html
```

範例結果：新增 A04、刪除 A03、修改 A02，另有新欄 `reviewer` 與舊欄 `legacy_note` 的變更。A01 的分數差距在指定容許範圍內，因此不列為更動。範例資料全部是自製的。

回傳碼：0 沒差異、1 有差異且已產出報告、2 輸入或寫檔錯誤。重跑時請換報告檔名，避免不小心覆蓋上一份。請注意，報告會包含原表格的值，分享前先確認內容可以外流。
