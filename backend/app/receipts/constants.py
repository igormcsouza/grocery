API_HOST = "nfce.sefaz.ce.gov.br"
PAGE_PATHS = {"/pages/shownfce.html"}  # the QR address, compared lowercase
API_PATHS = {"2": "/nfce/api/notasFiscal/qrcodev2/", "3": "/nfce/api/notasFiscal/qrcodev3/"}
TIMEOUT, MAX_BYTES = 8, 1_000_000
RATE_PER_MINUTE = 10
PRODUCTION = "1"  # tipo_ambiente: only the production service is ever contacted
