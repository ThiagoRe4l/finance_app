"""Arquivos sintéticos de fatura para `test_invoice_files.py`.

Lançamentos inventados (nenhuma fatura real no repositório). O XLSX é montado à
mão, sem `openpyxl`, para o leitor não ser testado contra o próprio escritor. O
XLS é binário e fica em `fixtures/fatura.xls`, gerado uma vez com `xlwt`.
"""

import io
import pathlib
import zipfile
from xml.sax.saxutils import escape

XLS = pathlib.Path(__file__).parent / "fixtures" / "fatura.xls"

# Mesmo formato do CSV do Nubank: vírgula decimal entre aspas, menos com espaço.
NUBANK_CSV = """date,title,amount
2026-12-21,Padaria Exemplo,"16,97"
2026-12-16,Oficina Exemplo - Parcela 1/2,"147,00"
2026-12-09,Pagamento recebido,"- 3.000,17"
2026-12-08,Estorno Loja Exemplo,"- 20,00"
"""


def make_ofx(rows, *, xml=False, org="NU PAGAMENTOS S.A."):
    """`rows`: (AAAAMMDD, valor, descrição). SGML (1.x) não fecha as tags folha."""
    def leaf(tag, value):
        return f"<{tag}>{value}" + (f"</{tag}>" if xml else "")

    head = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<?OFX OFXHEADER="200" VERSION="211"?>\n'
        if xml else
        "OFXHEADER:100\nDATA:OFXSGML\nVERSION:102\nENCODING:USASCII\nCHARSET:1252\n\n"
    )
    body = "\n".join(
        "<STMTTRN>" + leaf("TRNTYPE", "DEBIT") + "\n" + leaf("DTPOSTED", f"{day}000000[-3:BRT]")
        + "\n" + leaf("TRNAMT", amount) + "\n" + leaf("FITID", str(n)) + "\n"
        + leaf("MEMO", memo) + "\n</STMTTRN>"
        for n, (day, amount, memo) in enumerate(rows)
    )
    return (
        f"{head}<OFX><SIGNONMSGSRSV1><SONRS><FI>{leaf('ORG', org)}</FI></SONRS></SIGNONMSGSRSV1>\n"
        f"<CREDITCARDMSGSRSV1><CCSTMTTRNRS><CCSTMTRS><BANKTRANLIST>\n{body}\n"
        "</BANKTRANLIST></CCSTMTRS></CCSTMTTRNRS></CREDITCARDMSGSRSV1></OFX>"
    ).encode("utf-8" if xml else "cp1252")


def make_xlsx(rows, extra_entry=None) -> bytes:
    """Célula `str` vira texto, `int`/`float` vira número, e `("date", serial)` vira
    data do Excel (número com estilo de data)."""
    def cell(value):
        if isinstance(value, tuple):
            return f'<c s="1"><v>{value[1]}</v></c>'
        if isinstance(value, str):
            return f'<c t="inlineStr"><is><t>{escape(value)}</t></is></c>'
        return f"<c><v>{value}</v></c>"

    sheet = "".join("<row>" + "".join(map(cell, row)) + "</row>" for row in rows)
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pkg = "http://schemas.openxmlformats.org/package/2006"
    app = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    files = {
        "[Content_Types].xml": (
            f'<Types xmlns="{pkg}/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            f'<Override PartName="/xl/workbook.xml" ContentType="{app}.sheet.main+xml"/>'
            f'<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{app}.worksheet+xml"/>'
            f'<Override PartName="/xl/styles.xml" ContentType="{app}.styles+xml"/></Types>'
        ),
        "_rels/.rels": (
            f'<Relationships xmlns="{pkg}/relationships">'
            f'<Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>'
        ),
        "xl/workbook.xml": (
            f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>'
            '<sheet name="Fatura" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            f'<Relationships xmlns="{pkg}/relationships">'
            f'<Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/>'
            f'<Relationship Id="rId2" Type="{rel}/styles" Target="styles.xml"/></Relationships>'
        ),
        "xl/styles.xml": (
            f'<styleSheet xmlns="{main}"><fonts count="1"><font/></fonts>'
            '<fills count="1"><fill><patternFill patternType="none"/></fill></fills><borders count="1"><border/></borders>'
            '<cellStyleXfs count="1"><xf/></cellStyleXfs>'
            '<cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="14" applyNumberFormat="1"/></cellXfs></styleSheet>'
        ),
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{main}"><sheetData>{sheet}</sheetData></worksheet>',
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
        if extra_entry:
            archive.writestr(*extra_entry)
    return out.getvalue()
