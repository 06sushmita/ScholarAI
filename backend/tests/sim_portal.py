"""SIMULATED cross-category MahaDBT 2.0 portal for automated tests.

Everything here is invented test data ("Test ... Scheme", "MARKER-..."). It is NOT real MahaDBT content and
results from it must never be reported as real MahaDBT extraction.
"""
import fitz
import httpx

BASE = "https://mahadbt2.maharashtra.gov.in"
FILLER = "<p>SIMULATED listing page used only by automated tests; it contains no real scheme information at all.</p>"


def details(title, marker, extra=""):
    return (f"<html><body><main><h2>{title}</h2><h3>Scheme Description</h3><p>SIMULATED description for {title}. {marker}</p>"
            f"<h3>Eligibility Criteria</h3><ul><li>SIMULATED eligibility for {marker} only, used in automated tests.</li></ul>"
            f"<h3>Documents Required</h3><ul><li>SIMULATED document list for {marker}</li></ul>{extra}</main></body></html>")


def js_details(title, marker):
    body = details(title, marker).replace("<html><body>", "").replace("</body></html>", "").replace("'", "\\'")
    return f"<html><body><div id='d'>Loading…</div><script>setTimeout(function(){{document.getElementById('d').innerHTML='{body}'}},150)</script></body></html>"


def pdf_bytes(text):
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


HOME = f"""<html><body><header><a href="/">Home</a> <a href="/login">Login</a> <a href="/register">New Applicant Registration</a></header>
<section class="beneficiary-categories">
 <a href="/school-student">School Student</a> <a href="/college-student">College Student</a> <a href="/farmer">Farmer</a>
 <a href="/pensioner">Pensioner / Special Assistance Schemes</a> <a href="/divyang">Divyang</a>
 <div class="category-tile"><a href="/test-future-category">Test Future Category</a></div>
</section>
<a href="https://gr.maharashtra.gov.in/">Government Resolutions</a>
<p><a href="/women-labour-welfare">Women Empowerment, Labour and Other Welfare Schemes</a></p>{FILLER}</body></html>"""

SCHOOL = f"""<html><body><h3>Test School Department</h3>{FILLER}<table>
<tr><td>Test Merit Scholarship</td><td><a href="/school/merit/details">Details</a> <a href="/gr/school-merit.pdf">GR</a></td></tr>
<tr><td>Test School Uniform Aid</td><td><a href="/school/uniform/details">Details</a></td></tr></table></body></html>"""

COLLEGE_1 = f"""<html><body><h3>Test Higher Education Directorate</h3>{FILLER}
<div class="card"><h4>Test Merit Scholarship</h4><a href="/college/merit/details">Details</a></div>
<div class="card"><h4>Test College Scheme Two</h4><a href="/college/two/details">Details</a></div>
<ul class="pagination"><li><a href="/college-student?page=2">Next</a></li></ul></body></html>"""

COLLEGE_2 = f"""<html><body><h3>Test Higher Education Directorate</h3>{FILLER}
<div class="card"><h4>Test College Scheme Three</h4><a href="/college/three/details">Details</a></div>
<div class="card"><h4>Test College Scheme Four</h4><button onclick="document.body.insertAdjacentHTML('beforeend', '&lt;div role=&quot;dialog&quot; class=&quot;modal show&quot;&gt;&lt;h2&gt;Test College Scheme Four&lt;/h2&gt;&lt;h3&gt;Eligibility&lt;/h3&gt;&lt;p&gt;SIMULATED MARKER-C4 text long enough for the parser to keep it as extracted content.&lt;/p&gt;&lt;/div&gt;')">Details</button></div></body></html>"""

FARMER = """<html><body><div id="app">Loading schemes…</div><script>
function openD(k){ window.location.href = '/farmer/details?key=' + k; }
function showModal(){ document.body.insertAdjacentHTML('beforeend', '<div role="dialog" class="modal show"><h2>Test Farmer Scheme Three</h2><h3>Eligibility</h3><p>SIMULATED MARKER-F3 farmer eligibility text, long enough to be extracted by the parser in tests.</p></div>'); }
function page2(){ document.getElementById('app').innerHTML = '<h3>Test Agriculture Department</h3><p>SIMULATED page two of the farmer listing for automated tests only, no real data.</p><div class="card"><h4>Test Farmer Scheme Three</h4><button onclick="showModal()">Details</button></div><button disabled>Next</button>'; }
setTimeout(function(){ document.getElementById('app').innerHTML = '<h3>Test Agriculture Department</h3><p>SIMULATED page one of the farmer listing for automated tests only, no real data.</p><div class="card"><h4>Test Farmer Scheme One</h4><button onclick="openD(1)">Details</button></div><div class="card"><h4>Test Farmer Scheme Two</h4><button onclick="openD(2)">Details</button></div><button onclick="page2()">Next</button>'; }, 150);
</script></body></html>"""

PENSIONER = f"""<html><body><h3>Test Special Assistance Department</h3>{FILLER}
<div class="card"><h4>Test Pension Scheme Missing</h4><a href="/pension/missing/details">Details</a></div>
<div class="card"><h4>Test Pension Scheme Busy</h4><a href="/pension/busy/details">Details</a></div></body></html>"""

DIVYANG = f"""<html><body><h3>Test Divyang Welfare Department</h3>{FILLER}
<div class="card"><h4>Test Divyang Aid</h4><a href="/divyang/aid/details">Details</a></div>
<div class="card"><h4>Test Divyang Aid II</h4><a href="/divyang/aid2/details">Details</a></div>
<div class="card"><h4>Test Divyang Support</h4><a href="/divyang/support/details">Details</a></div></body></html>"""

WOMEN = f"""<html><body><h3>Test Women and Labour Department</h3>{FILLER}
<div class="card" data-scheme-id="W-101"><h4>Test Welfare Grant</h4><a href="/welfare/details?schemeId=W-101">Details</a></div>
<div class="card" data-scheme-id="W-102"><h4>Test Welfare Grant</h4><a href="/welfare/details?schemeId=W-102">Details</a></div></body></html>"""

FUTURE = f"""<html><body><h3>Test Future Department</h3>{FILLER}
<div class="card"><h4>Test Future Scheme</h4><a href="/future/one/details">Details</a></div></body></html>"""

AID_DOCS = '<p><a href="/docs/divyang-aid-guide.pdf">Guidelines</a> <a href="/docs/divyang-aid-annex.pdf">Annexure</a> <a href="/gr/divyang.pdf">GR</a></p>'


class SimPortal:
    def __init__(self):
        self.requested = []
        self.busy_ok = False
        self.pages = {
            "/": HOME, "/school-student": SCHOOL, "/farmer": FARMER, "/pensioner": PENSIONER, "/divyang": DIVYANG,
            "/women-labour-welfare": WOMEN, "/test-future-category": FUTURE,
            "/school/merit/details": details("Test Merit Scholarship", "MARKER-SCHOOL-MERIT"),
            "/school/uniform/details": details("Test School Uniform Aid", "MARKER-SCHOOL-UNIFORM"),
            "/college/merit/details": details("Test Merit Scholarship", "MARKER-COLLEGE-MERIT"),
            "/college/two/details": details("Test College Scheme Two", "MARKER-C2"),
            "/college/three/details": details("Test College Scheme Three", "MARKER-C3"),
            "/divyang/aid/details": details("Test Divyang Aid", "MARKER-DA1", AID_DOCS),
            "/divyang/aid2/details": details("Test Divyang Aid II", "MARKER-DA2"),
            "/divyang/support/details": details("Test Divyang Aid", "MARKER-WRONG-PAGE"),
            "/future/one/details": js_details("Test Future Scheme", "MARKER-FUTURE"),
        }

    def handler(self, request: httpx.Request) -> httpx.Response:
        url, path = str(request.url), request.url.path
        self.requested.append(url)
        html = lambda body, status=200: httpx.Response(status, headers={"content-type": "text/html; charset=utf-8"}, text=body)
        if path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private\n")
        if path == "/college-student":
            return html(COLLEGE_2 if request.url.params.get("page") == "2" else COLLEGE_1)
        if path == "/farmer/details":
            k = request.url.params.get("key")
            return html(js_details(f"Test Farmer Scheme {'One' if k == '1' else 'Two'}", f"MARKER-F{k}"))
        if path == "/welfare/details":
            sid = request.url.params.get("schemeId")
            return html(details("Test Welfare Grant", f"MARKER-{sid}"))
        if path == "/pension/busy/details":
            return html(details("Test Pension Scheme Busy", "MARKER-BUSY")) if self.busy_ok else html("busy", 503)
        if path == "/docs/divyang-aid-guide.pdf":
            return httpx.Response(200, headers={"content-type": "application/pdf"},
                                  content=pdf_bytes("SIMULATED guideline: applicant must be a resident of Maharashtra."))
        if path in self.pages:
            return html(self.pages[path])
        return html("not found", 404)

    def browser_route(self, url):
        r = self.handler(httpx.Request("GET", url))
        headers = {k: v for k, v in r.headers.items() if k.lower() == "location"}
        return r.status_code, r.headers.get("content-type", "text/html"), r.content, headers
