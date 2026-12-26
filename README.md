# ChalanAI

[![CI](https://github.com/hrithikcse/chalanai/actions/workflows/ci.yml/badge.svg)](https://github.com/hrithikcse/chalanai/actions/workflows/ci.yml)

**Turn Bengali and English receipts into clean, checked spreadsheets.**

Upload a photo of a receipt, invoice or handwritten cash memo. ChalanAI reads every line item, checks that the math
adds up, highlights anything doubtful, and exports the result to Excel.

Built on one idea: **the AI reads, the code checks, and a person decides.**

## Features

- **Bengali, English and mixed receipts**, printed or handwritten, including Bengali digits (০-৯)
- **Math validation:** checks every `quantity × price`, discount, VAT and grand total, and shows exactly what does not match
- **Double reading:** the AI reads each receipt twice, and cells where the two readings differ are highlighted
- **Poor-photo detection:** dark, blurry or small photos are cleaned up and always sent for review
- **Editable results:** fix any cell next to the original photo; changes are saved and checked again automatically
- **Clear status:** *Verified* or *Needs Review*, with the reason
- **Human in the loop:** Bengali receipts get a quick human confirmation before they are marked *Verified*
- **Excel and CSV export**, with a summary sheet and a line-item sheet
- **Batch upload** of images and PDFs, duplicate warnings, and a searchable history
- **Demo mode** with three sample receipts

## How it works

1. **Upload** a photo or PDF of the receipt
2. **Photo check:** dark or blurry photos are cleaned up first
3. **AI reads it twice**, and the two readings are compared
4. **Math validation** checks every row and the total
5. **Result:** *Verified*, or *Needs Review* with the doubtful cells highlighted
6. **Fix and confirm:** a person corrects a cell and the math is checked again
7. **Export** to Excel or CSV

The AI is told to copy what is printed and never to correct it. If a shop wrote `40 × 55 = 2,300`, ChalanAI keeps the
2,300 and flags the row, because the mistake on the paper is what the user needs to see.

## Tech stack

| | |
|---|---|
| **Frontend** | Next.js 16, React 19, TypeScript, Tailwind CSS |
| **Backend** | FastAPI, Pydantic, SQLite |
| **AI** | Google Gemini with structured JSON output |
| **Processing** | Pillow, NumPy, PyMuPDF, pandas, openpyxl |
| **Quality** | 80+ automated tests, GitHub Actions CI |

## Engineering highlights

- **Autosave that keeps edits in order**, so a slow save cannot overwrite a newer one
- **Private workspaces without sign-up:** each browser sees only its own receipts
- **Safe exports:** text from a receipt can never run as an Excel formula
- **Built for a small server:** image work runs one job at a time to limit memory use
- **Clear recovery** from AI timeouts, rate limits and malformed responses, with automatic retries
