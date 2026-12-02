# pdf2fxl-epub

PDF を **固定レイアウト（Fixed Layout）の EPUB3** に変換するスクリプトです。

- PDF の各ページを画像化し、レイアウトを崩さずに EPUB 化します
- **1ページ目を表紙**として設定します（EPUB3 の `cover-image` と EPUB2 互換の `<meta name="cover">` の両方）
- PDF のしおり（最上位レベル）を目次に変換します
- `--text-layer` で PDF の文字を透明テキストとして重ね、**ハイライト・検索・コピー**ができるようにします

## 必要なもの

- Python 3.9 以上
- [PyMuPDF](https://pymupdf.readthedocs.io/)

```powershell
pip install pymupdf
```

## 使い方

```powershell
python pdf2fxl_epub.py input.pdf
```

出力先を省略すると、PDF と同じ場所に同名の `.epub` を作ります。

```powershell
# 横書き（左綴じ）の本を、ハイライト可能な EPUB に
python pdf2fxl_epub.py input.pdf -o out.epub --dir ltr --text-layer

# 書名・著者を指定し、解像度を上げる
python pdf2fxl_epub.py input.pdf --title "書名" --author "著者" --dpi 300
```

## オプション

| オプション | 内容 | 既定値 |
|---|---|---|
| `-o`, `--output` | 出力する EPUB のパス | PDF と同名 |
| `--title` | 書名 | PDF のメタデータ → ファイル名 |
| `--author` | 著者名 | PDF のメタデータ |
| `--lang` | 言語コード | `ja` |
| `--dir` | ページ送り方向。`rtl`＝右綴じ（縦書きの本）、`ltr`＝左綴じ（横書きの本） | `rtl` |
| `--dpi` | ページを画像化する解像度 | `200` |
| `--format` | 画像形式（`jpeg` / `png`） | `jpeg` |
| `--quality` | JPEG の品質 | `90` |
| `--text-layer` | 透明テキスト層を追加して、ハイライト・検索・コピーを可能にする | 無効 |
| `--debug-text` | （確認用）透明テキストを赤く表示して位置ずれを確認する。`--text-layer` も有効になる | 無効 |

## テキスト層（`--text-layer`）について

PDF に埋め込まれた文字を1文字ずつ位置つきで取り出し、ページ画像の同じ位置に透明な文字として配置します。見た目はページ画像のままで、リーダー上では文字の選択・ハイライト・検索ができます。

- PDF に文字データがあることが前提です。スキャン画像だけの PDF は、先に OCR をかけてください
- 図の中の文字など、PDF 上で画像になっている部分は選択できません
- フォントの違いにより、選択範囲が見た目と少しずれることがあります。`--debug-text` で確認できます
- 固定レイアウト EPUB でハイライトできるかはリーダー次第です

| リーダー | 固定レイアウトでのハイライト |
|---|---|
| Apple Books | 可 |
| Kobo | 可（機種・アプリにより差あり） |
| Thorium Reader | 可 |
| Google Play ブックス | おおむね可 |
| Kindle（Send to Kindle） | ほぼ不可 |

## 出力される EPUB の構成

```
mimetype                    先頭・無圧縮
META-INF/container.xml
OEBPS/content.opf           rendition:layout = pre-paginated
OEBPS/nav.xhtml             目次（PDF のしおり）とランドマーク（表紙）
OEBPS/images/p0001.jpg ...  ページ画像（p0001 が表紙）
OEBPS/xhtml/p0001.xhtml ... 各ページ（viewport を画像の画素数に合わせる）
```

仕上がりの検証には [EPUBCheck](https://github.com/w3c/epubcheck) が使えます。
