from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

OUT = "Samarth_eGov_AI_Production_Roadmap.docx"
BLUE = "1F4E78"
LIGHT_BLUE = "D9EAF7"
PALE = "F4F7FA"
GRAY = "666666"

def shade(cell, color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:fill'), color)
    tcPr.append(shd)

def set_cell_margins(cell, top=90, start=120, bottom=90, end=120):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcMar = tcPr.first_child_found_in('w:tcMar')
    if tcMar is None:
        tcMar = OxmlElement('w:tcMar')
        tcPr.append(tcMar)
    for m, v in [('top', top), ('start', start), ('bottom', bottom), ('end', end)]:
        node = tcMar.find(qn(f'w:{m}'))
        if node is None:
            node = OxmlElement(f'w:{m}')
            tcMar.append(node)
        node.set(qn('w:w'), str(v)); node.set(qn('w:type'), 'dxa')

def set_width(cell, width):
    tcPr = cell._tc.get_or_add_tcPr()
    tcW = tcPr.find(qn('w:tcW'))
    if tcW is None:
        tcW = OxmlElement('w:tcW'); tcPr.append(tcW)
    tcW.set(qn('w:w'), str(width)); tcW.set(qn('w:type'), 'dxa')

def add_text(p, text, bold=False, color=None, size=None):
    r = p.add_run(text)
    r.bold = bold
    r.font.name = 'Calibri'
    r._element.rPr.rFonts.set(qn('w:ascii'), 'Calibri')
    r._element.rPr.rFonts.set(qn('w:hAnsi'), 'Calibri')
    if color: r.font.color.rgb = RGBColor.from_string(color)
    if size: r.font.size = Pt(size)
    return r

def add_bullet(doc, text, level=0):
    p = doc.add_paragraph(style='List Bullet' if level == 0 else 'List Bullet 2')
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.1
    add_text(p, text)

def add_number(doc, text):
    p = doc.add_paragraph(style='List Number')
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.12
    add_text(p, text)

def add_callout(doc, label, text):
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.autofit = False
    cell = table.cell(0,0); set_width(cell, 9360); set_cell_margins(cell, 130, 180, 130, 180); shade(cell, LIGHT_BLUE)
    p = cell.paragraphs[0]; p.paragraph_format.space_after = Pt(0)
    add_text(p, label + ': ', bold=True, color=BLUE)
    add_text(p, text)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)

def add_table(doc, headers, rows, widths):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.LEFT; table.autofit = False
    hdr = table.rows[0]
    for i, text in enumerate(headers):
        cell = hdr.cells[i]; set_width(cell, widths[i]); set_cell_margins(cell); shade(cell, BLUE)
        p = cell.paragraphs[0]; p.paragraph_format.space_after = Pt(0)
        add_text(p, text, bold=True, color='FFFFFF', size=9.5)
    for idx, row in enumerate(rows):
        cells = table.add_row().cells
        for i, text in enumerate(row):
            cell = cells[i]; set_width(cell, widths[i]); set_cell_margins(cell)
            if idx % 2 == 1: shade(cell, PALE)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
            p = cell.paragraphs[0]; p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing = 1.05
            add_text(p, text, size=9)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)

doc = Document()
sec = doc.sections[0]
sec.top_margin = Inches(0.8); sec.bottom_margin = Inches(0.75); sec.left_margin = Inches(0.85); sec.right_margin = Inches(0.85)
sec.header_distance = Inches(0.35); sec.footer_distance = Inches(0.35)

styles = doc.styles
normal = styles['Normal']; normal.font.name = 'Calibri'; normal._element.rPr.rFonts.set(qn('w:ascii'), 'Calibri'); normal._element.rPr.rFonts.set(qn('w:hAnsi'), 'Calibri'); normal.font.size = Pt(10.5); normal.paragraph_format.space_after = Pt(6); normal.paragraph_format.line_spacing = 1.15
for n, size, color, before, after in [('Heading 1',16,BLUE,16,6),('Heading 2',13,BLUE,12,5),('Heading 3',11,'1F4E78',8,3)]:
    s=styles[n]; s.font.name='Calibri'; s._element.rPr.rFonts.set(qn('w:ascii'),'Calibri'); s._element.rPr.rFonts.set(qn('w:hAnsi'),'Calibri'); s.font.size=Pt(size); s.font.bold=True; s.font.color.rgb=RGBColor.from_string(color); s.paragraph_format.space_before=Pt(before); s.paragraph_format.space_after=Pt(after); s.paragraph_format.keep_with_next=True

header = sec.header.paragraphs[0]; header.alignment = WD_ALIGN_PARAGRAPH.RIGHT; header.paragraph_format.space_after = Pt(0); add_text(header, 'Samarth eGov AI | Production Roadmap', color=GRAY, size=8.5)
footer = sec.footer.paragraphs[0]; footer.alignment = WD_ALIGN_PARAGRAPH.CENTER; footer.paragraph_format.space_after = Pt(0); add_text(footer, 'Internal planning document | August 2026', color=GRAY, size=8)

# Cover
p=doc.add_paragraph(); p.paragraph_format.space_before=Pt(70); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
add_text(p,'SAMARTH eGOV AI',bold=True,color=BLUE,size=14)
p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.space_before=Pt(10); p.paragraph_format.space_after=Pt(8)
add_text(p,'Production-Ready Chatbot\nRoadmap & Implementation Workflow',bold=True,color='17365D',size=25)
p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.space_after=Pt(26)
add_text(p,'Current-state assessment, target architecture, execution phases, and launch plan',color=GRAY,size=13)
table=doc.add_table(rows=3, cols=2); table.alignment=WD_TABLE_ALIGNMENT.CENTER; table.autofit=False
for r,(a,b) in enumerate([('Project status','RAG backend foundation implemented'),('Primary goal','Secure, cited, frontend-enabled production chatbot'),('Prepared','August 2026')]):
    c1,c2=table.rows[r].cells; set_width(c1,2600); set_width(c2,5000); set_cell_margins(c1);set_cell_margins(c2);shade(c1,BLUE);shade(c2,PALE)
    add_text(c1.paragraphs[0],a,bold=True,color='FFFFFF',size=9.5); add_text(c2.paragraphs[0],b,size=9.5)
doc.add_page_break()

doc.add_heading('1. Executive Summary', level=1)
doc.add_paragraph('The project already has a functioning Retrieval-Augmented Generation (RAG) backend for Samarth eGov manuals. A PDF is extracted, split into chunks, embedded by Ollama, indexed in ChromaDB, retrieved for a user question, and passed to an Ollama chat model to return an answer with source metadata.')
add_callout(doc, 'Current position', 'The core proof-of-concept works locally. The next objective is to turn it into a dependable product: page-accurate citations, document management, a polished frontend, secure APIs, observability, and a production deployment path.')
doc.add_heading('2. What Is Implemented Today', level=1)
add_table(doc, ['Area','Current implementation','Status'], [
('API','FastAPI application with GET / and POST /chat returning answer and sources.','Implemented'),
('Chat pipeline','RetrievalService -> PromptService -> LLMService -> ChatResult.','Implemented'),
('LLM and embeddings','Local Ollama using qwen2.5:3b and nomic-embed-text.','Implemented'),
('Ingestion','Finds PDFs, calculates SHA-256 hash, handles duplicate/modified/deleted documents.','Implemented'),
('Vector store','Persistent ChromaDB collection with source, chunk index, file hash and optional page metadata.','Implemented'),
('Prompt guardrails','Answers only from context and uses a fixed no-answer response.','Implemented'),
('Validation','Python source compilation passed.','Implemented'),
('Frontend, auth, CI/CD','No product frontend or production platform layer currently exists.','Pending')
], [1800,5700,1200])

doc.add_heading('3. Current Working Workflow', level=1)
for item in [
'Manual PDFs are placed in data/manuals locally.',
'The ingestion command scans all PDFs, hashes each source, and detects new, changed, duplicate, or deleted documents.',
'PyMuPDF extracts text. RecursiveCharacterTextSplitter creates chunks using a 1000-character size and 200-character overlap.',
'Each chunk receives an Ollama embedding and is upserted into the persistent ChromaDB collection.',
'A client calls POST /chat with a question.',
'The question is embedded, Chroma retrieves candidate chunks, duplicates are removed, and the top context is assembled.',
'The prompt combines context, source metadata, and user question, then Ollama returns an answer.',
'The API returns answer plus source metadata.'
]: add_number(doc,item)

doc.add_heading('4. Important Gaps and Risks', level=1)
add_table(doc, ['Priority','Gap / risk','Why it matters','Required outcome'], [
('P0','No frontend','Users cannot use the product without Swagger/curl.','Responsive chat and admin dashboard.'),
('P0','Page citation loss','PDF pages are merged before chunking, so page is normally empty.','Page-aware chunks and reliable citations.'),
('P0','No auth or authorization','Any caller can query the API if exposed.','Login, roles, document permissions, rate limits.'),
('P0','No error/reliability layer','Ollama, Chroma, empty DB, and bad uploads can expose failures.','Stable API errors, health checks, retries and fallbacks.'),
('P1','No document APIs/jobs','Documents require local folder + CLI ingestion.','Upload, status, reindex, delete, background jobs.'),
('P1','No chat persistence','No conversations, history, feedback, or analytics.','PostgreSQL-backed product records.'),
('P1','Basic retrieval only','No score threshold, reranking, hybrid search, or evaluation.','Measured grounded retrieval quality.'),
('P1','No deployment setup','No containers, locked dependencies, CI, monitoring, backups.','Repeatable and observable production releases.'),
('P2','Duplicate config modules','app/config.py and app/core/config.py overlap.','One environment-driven settings source.'),
('P2','Manual test scripts','Most tests are runnable scripts rather than isolated assertions.','Automated pytest unit/integration tests.')
], [650,2200,3300,3210])

doc.add_heading('4.1 Confirmed Next Build Sequence', level=2)
doc.add_paragraph('The following eight items are the agreed next workstream after the current RAG baseline. They are ordered to minimize rework: answer quality and state management first, then user experience, then security and release hardening.')
add_table(doc, ['Order','Workstream','What must be built','Dependency / completion signal'], [
('1','Conversation Memory','Conversation-scoped memory window; summarize older turns; send relevant prior user/assistant context into the prompt; persist only authorized conversation context.','Needs conversation IDs and a strict token/context budget. Completion: follow-up questions resolve correctly without unrelated-memory leakage.'),
('2','MMR Retrieval Optimization','Use Maximal Marginal Relevance to select relevant but non-redundant chunks; expose fetch_k, lambda_mult and top_k settings; benchmark against current similarity-only retrieval.','Needs page-aware metadata and evaluation questions. Completion: higher evidence coverage with less duplicate context.'),
('3','Streaming Responses','Replace one-shot answer delivery with SSE token streaming; emit start, delta, citation and completion/error events; support client cancellation.','Needs robust error handling. Completion: UI displays a progressive answer and stops safely on cancellation.'),
('4','Chat History','Persist conversations, messages, citations, timestamps, model metadata and feedback; add create/list/open/delete conversation endpoints.','Needs PostgreSQL and authenticated user identity. Completion: users can resume, rename and delete their own chats.'),
('5','Frontend Chat UI/UX','Next.js responsive chat experience with conversation sidebar, composer, streamed markdown, loading/empty/error states and mobile/accessibility support.','Consumes streaming and history APIs. Completion: non-technical users can use chat without Swagger/curl.'),
('6','Source Citation UI','Clickable citation cards, source filename/page/section, PDF preview or viewer deep-link, and source list attached to each answer.','Requires page-aware chunk ingestion. Completion: each answer source can be verified in one click.'),
('7','Authentication','Login/session or JWT, roles (admin/editor/viewer), protected APIs, per-user history and document permissions.','Needed before exposing product externally. Completion: unauthorized access and cross-user history access are blocked.'),
('8','Final production hardening','Rate limits, CORS allowlist, observability, Docker, CI/CD, backups, security tests, load tests, staging and rollout controls.','Build after core product paths are stable. Completion: deploy/recovery/security/quality gates pass.')
], [600,1750,4300,2710])
add_callout(doc, 'Important sequencing note', 'Conversation Memory is useful only when it is scoped to a persisted conversation and bounded by a token budget. MMR should be measured against the current retriever using the same question set; it should not be accepted only because answers feel different.')

doc.add_page_break()
doc.add_heading('5. Recommended Target Architecture', level=1)
doc.add_paragraph('The production design should keep the existing RAG service boundaries but add durable product infrastructure around them.')
add_table(doc, ['Layer','Recommended responsibility','Suggested technology'], [
('Frontend','Chat UI, citations, PDF preview, document management, admin analytics.','Next.js, TypeScript, Tailwind CSS, shadcn/ui'),
('Backend API','Auth, streaming chat, conversation APIs, document APIs, validation and RBAC.','FastAPI'),
('Async worker','PDF extraction, OCR fallback, chunking, embeddings, indexing, retryable jobs.','Celery/RQ/Arq with Redis'),
('Relational DB','Users, roles, conversations, messages, documents, jobs, feedback and audit events.','PostgreSQL'),
('Vector DB','Embeddings, chunk metadata, filtered retrieval.','Qdrant for production; Chroma acceptable for local baseline'),
('Object storage','Original PDFs and generated assets.','S3-compatible storage / MinIO'),
('AI runtime','Embeddings, retrieval orchestration, answer generation.','Ollama initially; hosted or GPU inference option later'),
('Operations','Containerization, CI, logs, metrics, alerts, backups.','Docker, GitHub Actions, Sentry, Prometheus/Grafana')
], [1200,4700,3460])
add_callout(doc, 'Architecture rule', 'The FastAPI application should never depend on a browser session or local folder. Documents, jobs, users, conversations and operational state must be persisted in managed services so the chatbot remains reliable after restart or scale-out.')

doc.add_heading('6. Detailed Delivery Roadmap', level=1)
phases = [
('Phase 0 - Stabilize the Existing Baseline', [
'Create pyproject.toml or requirements.txt with pinned/locked versions; document Python and Ollama versions.',
'Create .env.example and migrate model names, chunk parameters, database URLs, CORS origins and storage configuration into one Settings class.',
'Remove the duplicate configuration module and keep only one source of truth.',
'Add /health/live and /health/ready endpoints; readiness verifies vector store and model availability.',
'Add centralized exception handlers, structured logs, request IDs and safe user-facing error messages.',
'Convert manual scripts into pytest tests with assertions and mock Ollama/Chroma boundaries.'
], 'Exit criterion: a clean machine can configure, test, ingest sample data, and start the API reproducibly.'),
('Phase 1 - Make Retrieval and Citations Trustworthy', [
'Extract PDF content page-by-page instead of concatenating all pages into one string.',
'Persist document ID, filename, version, page_start, page_end, heading/section, chunk index, hash and indexed timestamp on every chunk.',
'Batch embedding requests; do not call the embedding model one chunk at a time for large manuals.',
'Retrieve a wider candidate set, preserve scores, apply a minimum relevance threshold, and return a safe no-answer result when evidence is weak.',
'Add reranking after initial retrieval; send only the best supported chunks to the LLM.',
'Return structured inline citations such as [Student Import Manual, p. 12] and enable exact PDF page navigation.',
'Build a 50-100 question benchmark with expected answer/source/page and measure retrieval hit rate, groundedness, hallucination rate and latency.'
], 'Exit criterion: every displayed source maps to the actual manual and page; quality is measured rather than assumed.'),
('Phase 2 - Add Product Data and Document Operations', [
'Introduce PostgreSQL schema for users, roles, documents, document_versions, ingestion_jobs, conversations, messages, feedback and audit_events.',
'Store original PDFs in S3/MinIO, not only a local ignored folder.',
'Implement upload validation: allowed types, file size, corrupt file handling, duplicate detection and optional malware scanning.',
'Create background ingestion jobs with progress, retries, job logs, idempotency and clear failed/ready states.',
'Create document APIs for list, upload, status, reindex, version history and safe delete.',
'On delete, remove vectors, file storage object and associated records through controlled cleanup.'
], 'Exit criterion: an administrator can manage manuals entirely from the product without CLI access.'),
('Phase 3 - Build the Chat Backend Experience', [
'Add JWT or session authentication and role-based access control: admin, editor and viewer.',
'Build conversation, message and feedback APIs; save retrieval sources, model version, latency and feedback with each answer.',
'Implement server-sent events (SSE) for token streaming so replies feel immediate.',
'Support conversation-aware follow-up questions while keeping retrieved evidence authoritative.',
'Add rate limits using Redis, request validation, CORS allowlist and payload size limits.',
'Add document-level filters/permissions, especially if more than one institution will use the platform.'
], 'Exit criterion: authenticated users can stream chats, revisit history, provide feedback, and access only permitted content.'),
('Phase 4 - Build the Frontend', [
'Create a Next.js TypeScript app with a clean responsive layout and an API client layer.',
'Implement Login, Chat, History, Documents, Settings and Admin Analytics pages.',
'Chat interface: sidebar with conversations, streamed messages, markdown rendering, source cards, PDF page preview, copy button and suggested follow-ups.',
'Document dashboard: upload PDFs, show ingestion progress/status, file/version metadata, reindex and delete controls.',
'Add loading, empty, no-answer, permission-denied and service-down states; ensure keyboard navigation and mobile support.',
'Add thumbs up/down feedback with optional correction text.'
], 'Exit criterion: non-technical university staff can upload a manual, see it index, ask questions and verify sources.'),
('Phase 5 - Security, Observability and Operations', [
'Harden secrets management; never commit keys or expose internal model/vector errors to the client.',
'Treat manual text as untrusted retrieval data and protect against prompt injection with system rules and context delimiters.',
'Add Sentry/error reporting, structured JSON logs, metrics, dashboards and alerts.',
'Track p50/p95 latency, no-answer rate, ingestion failures, feedback ratio, source-click rate and active users.',
'Schedule PostgreSQL backups, object storage versioning and a tested vector-index rebuild procedure.',
'Prepare privacy retention rules, audit logs and deletion workflows appropriate for university data.'
], 'Exit criterion: the service can be diagnosed, restored, monitored and secured under real usage.'),
('Phase 6 - Deployment and Release', [
'Create Dockerfiles for frontend, FastAPI API and ingestion worker; use Docker Compose for local development.',
'Set up CI: lint, type checks, unit tests, integration tests, frontend tests, container build, dependency scanning and RAG evaluation.',
'Deploy first to staging with separate services for API, worker, PostgreSQL, Redis, object storage and vector database.',
'Run load testing, security checks, backup restore drills and a user acceptance test with real manuals.',
'Release gradually, monitor metrics and retain rollback-capable image/database migration procedures.'
], 'Exit criterion: staging and production deploys are repeatable, observable and rollback-safe.')]
for title, items, exit_text in phases:
    doc.add_heading(title, level=2)
    for x in items: add_bullet(doc,x)
    add_callout(doc, 'Definition of done', exit_text)

doc.add_page_break()
doc.add_heading('7. API Contract to Build', level=1)
add_table(doc, ['Method','Endpoint','Purpose'], [
('POST','/api/v1/chat/stream','Stream answer, citations and status events.'),
('POST','/api/v1/conversations','Create a conversation.'),
('GET','/api/v1/conversations','List user conversations.'),
('GET / DELETE','/api/v1/conversations/{id}','Read or remove one conversation.'),
('POST','/api/v1/documents','Upload document and start ingestion job.'),
('GET','/api/v1/documents','List documents with status and permissions.'),
('POST','/api/v1/documents/{id}/reingest','Create a new ingestion job/version.'),
('DELETE','/api/v1/documents/{id}','Remove document, vectors and source file safely.'),
('GET','/api/v1/jobs/{id}','Return ingestion progress and error details.'),
('POST','/api/v1/feedback','Store answer usefulness/correction feedback.'),
('POST','/api/v1/auth/login','Authenticate user.'),
('GET','/health/live and /health/ready','Operational health checks.')
], [1000,3500,4860])

doc.add_heading('8. End-to-End User Workflows', level=1)
doc.add_heading('8.1 Administrator document workflow', level=2)
for x in ['Admin signs in and opens Documents.','Admin uploads a PDF; backend validates and stores original file.','A job is queued; UI shows extracting, chunking, embedding and indexing progress.','On success, document becomes Ready with version, chunk count and page metadata.','Admin can reindex on a new version or delete the document safely.']: add_number(doc,x)
doc.add_heading('8.2 End-user chat workflow', level=2)
for x in ['User signs in and starts a new conversation.','User asks a question in Hindi or English.','Backend validates access, retrieves allowed evidence, reranks it and checks relevance.','Answer streams in the UI with clear language and inline citations.','User opens a citation to verify the source PDF page, then supplies helpful/not helpful feedback.']: add_number(doc,x)

doc.add_heading('9. Quality Gates Before Production', level=1)
for x in [
'Citation test: sample answers cite the correct document and page.',
'Groundedness test: benchmark questions do not produce unsupported answers.',
'No-answer test: out-of-manual questions return the approved fallback.',
'Security test: unauthorized users cannot access documents or chat data.',
'Upload test: invalid, duplicate, changed and scanned PDFs are handled safely.',
'Resilience test: vector DB/model downtime produces graceful errors and logs.',
'Performance test: define and meet p95 response latency under expected concurrent users.',
'Recovery test: restore PostgreSQL and rebuild vector index from stored source PDFs.',
'Usability test: university staff complete upload-to-answer flow without developer assistance.'
]: add_bullet(doc,x)

doc.add_heading('10. Recommended Execution Order', level=1)
for x in [
'Stabilize configuration, tests, health checks and error handling.',
'Implement page-aware ingestion and citation-quality evaluation.',
'Introduce PostgreSQL, document storage and background ingestion jobs.',
'Build streaming chat, conversations, feedback, authentication and API security.',
'Build Next.js chat and document-management frontend.',
'Containerize, automate CI/CD, deploy staging and instrument monitoring.',
'Run benchmark, UAT, load/security/recovery tests, then launch gradually.'
]: add_number(doc,x)
add_callout(doc, 'Recommended immediate next step', 'Start with Phase 0 and Phase 1. A polished frontend should sit on top of reliable, page-accurate RAG; otherwise users will receive answers they cannot confidently verify.')

doc.add_heading('11. Final Production Definition', level=1)
doc.add_paragraph('The project is production-ready when a permitted user can log in, upload or access approved manuals, ask a question through a responsive frontend, receive a streamed answer that is grounded in retrieved evidence, open exact citations at the correct PDF page, give feedback, and have the entire interaction secured, logged, monitored, backed up and deployable through a repeatable release pipeline.')

doc.core_properties.title = 'Samarth eGov AI Production Roadmap'
doc.core_properties.subject = 'Current-state assessment and complete production workflow'
doc.core_properties.author = 'Codex'
doc.save(OUT)
print(OUT)
