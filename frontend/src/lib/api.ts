/**
 * API Client for Prompt Master Backend
 */

const RAW_API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

const API_BASE_URL = RAW_API_BASE_URL.replace(/\/+$/, "");

const DEFAULT_TIMEOUT_MS = 15000;
const RETRY_TIMEOUT_MS = 25000;
const LONG_TIMEOUT_MS = 60000;

export const SUPPORTED_FILE_ACCEPT =
  ".txt,.md,.pdf,.docx,.csv,.json,.py,.js,.ts,.tsx,.jsx,.html,.css,.sql,.yaml,.yml,.xml";

export interface OptimizeRequest {
  prompt: string;
  goal: string;
  force_agent?: "coding" | "creative" | "analyst" | "general" | null;
  project_id?: string | null;
}

export interface RoutingInfo {
  confidence: number;
  reasoning: string;
}

export interface OptimizeResponse {
  original_prompt: string;
  goal: string;
  agent: string;
  routing: RoutingInfo;
  score: number;
  rubric_breakdown?: Record<string, number> | null;
  rubric_weights?: Record<string, number> | null;
  feedback: string;
  optimized_prompt: string;
  retrieval_mode?: string | null;
  context_files_used?: string[];
  history_saved?: boolean;
  error?: string | null;
}

export interface Agent {
  name: string;
  description: string;
  rubric?: Record<string, { weight: number; description: string }>;
}

export interface AgentsResponse {
  agents: Agent[];
}

export interface Project {
  id: string;
  name: string;
  created_at?: string;
}

export interface ProjectsResponse {
  projects: Project[];
}

export interface ProjectFileItem {
  name: string;
  size: number;
  created_at?: string | null;
  path: string;
}

export interface ProjectFilesResponse {
  files: ProjectFileItem[];
}

export interface UploadContextResponse {
  message: string;
  storage_path: string;
  filename: string;
  chunks_created: number;
  vectors_stored: number;
  status: string;
  retrieval_mode: string;
}

export interface PromptHistoryItem {
  id: string;
  prompt_text: string;
  agent_used: string;
  score: number;
  optimized_prompt?: string;
  created_at?: string;
  project_name?: string;
}

export interface PromptHistoryResponse {
  history: PromptHistoryItem[];
}

export interface HealthResponse {
  status: string;
  version: string;
  agents_available: string[];
  services?: Record<string, boolean>;
}

function parseErrorMessage(body: unknown, fallback: string): string {
  if (!body || typeof body !== "object") return fallback;
  const detail = (body as { detail?: unknown }).detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const messages = detail
      .map((item) =>
        item && typeof item === "object" && "msg" in item
          ? String((item as { msg: unknown }).msg)
          : ""
      )
      .filter(Boolean);
    if (messages.length > 0) return messages.join("; ");
  }
  return fallback;
}

class ApiClient {
  private token: string | null = null;
  private tokenRefreshCallback: (() => Promise<string | null>) | null = null;

  setToken(token: string | null) {
    this.token = token;
  }

  setTokenRefreshCallback(callback: (() => Promise<string | null>) | null) {
    this.tokenRefreshCallback = callback;
  }

  private async refreshToken(): Promise<string | null> {
    if (this.tokenRefreshCallback) {
      try {
        const newToken = await this.tokenRefreshCallback();
        this.token = newToken;
        return newToken;
      } catch {
        return null;
      }
    }
    return this.token;
  }

  private getHeaders(includeJsonContentType: boolean = true): HeadersInit {
    const headers: Record<string, string> = {};
    if (includeJsonContentType) {
      headers["Content-Type"] = "application/json";
    }
    if (this.token) {
      headers["Authorization"] = `Bearer ${this.token}`;
    }
    return headers;
  }

  private isNetworkError(err: unknown): boolean {
    if (err instanceof TypeError) return true;
    if (err instanceof DOMException && err.name === "AbortError") return false;
    return false;
  }

  private createRequestSignal(
    timeoutMs: number,
    externalSignal?: AbortSignal | null
  ): {
    signal: AbortSignal;
    didTimeout: () => boolean;
    cleanup: () => void;
  } {
    const controller = new AbortController();
    let timedOut = false;

    const onExternalAbort = () => {
      controller.abort(externalSignal?.reason);
    };

    if (externalSignal) {
      if (externalSignal.aborted) {
        controller.abort(externalSignal.reason);
      } else {
        externalSignal.addEventListener("abort", onExternalAbort, {
          once: true,
        });
      }
    }

    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, timeoutMs);

    return {
      signal: controller.signal,
      didTimeout: () => timedOut,
      cleanup: () => {
        clearTimeout(timer);
        if (externalSignal) {
          externalSignal.removeEventListener("abort", onExternalAbort);
        }
      },
    };
  }

  private async request<T>(
    endpoint: string,
    options: RequestInit = {},
    retryOnAuth: boolean = true,
    networkRetries?: number,
    timeoutMs: number = DEFAULT_TIMEOUT_MS
  ): Promise<T> {
    const url = `${API_BASE_URL}${endpoint}`;
    const isFormData =
      typeof FormData !== "undefined" && options.body instanceof FormData;
    const method = (options.method || "GET").toUpperCase();
    const isIdempotent = method === "GET" || method === "HEAD";
    const maxRetries =
      typeof networkRetries === "number"
        ? networkRetries
        : isIdempotent
        ? 2
        : 0;

    let lastError: unknown;
    let timeoutRetriesUsed = 0;

    for (let attempt = 0; attempt <= maxRetries; attempt++) {
      if (attempt > 0) {
        await new Promise((resolve) =>
          setTimeout(resolve, 500 * Math.pow(2, attempt - 1))
        );
      }

      const attemptTimeoutMs =
        attempt > 0 && isIdempotent
          ? Math.max(timeoutMs, RETRY_TIMEOUT_MS)
          : timeoutMs;

      const { signal, didTimeout, cleanup } = this.createRequestSignal(
        attemptTimeoutMs,
        options.signal
      );

      try {
        const response = await fetch(url, {
          ...options,
          signal,
          headers: {
            ...this.getHeaders(!isFormData),
            ...options.headers,
          },
        });

        if (
          response.status === 401 &&
          retryOnAuth &&
          this.tokenRefreshCallback
        ) {
          const newToken = await this.refreshToken();
          if (newToken) {
            return this.request<T>(endpoint, options, false, 0, timeoutMs);
          }
        }

        if (!response.ok) {
          const errorBody = await response.json().catch(() => null);
          const message = parseErrorMessage(
            errorBody,
            `API Error: ${response.status}`
          );
          const err = new Error(message) as Error & {
            status?: number;
            retryAfterSeconds?: number;
          };
          err.status = response.status;
          const retryAfterRaw = response.headers?.get("Retry-After");
          if (retryAfterRaw) {
            const parsedSeconds = Number(retryAfterRaw);
            if (Number.isFinite(parsedSeconds) && parsedSeconds >= 0) {
              err.retryAfterSeconds = Math.ceil(parsedSeconds);
            } else {
              const retryDate = Date.parse(retryAfterRaw);
              if (!Number.isNaN(retryDate)) {
                err.retryAfterSeconds = Math.max(
                  0,
                  Math.ceil((retryDate - Date.now()) / 1000)
                );
              }
            }
          }
          throw err;
        }

        return (await response.json()) as T;
      } catch (err) {
        if (didTimeout()) {
          const timeoutErr = new Error(
            "Request timed out. Please check your connection and try again."
          );
          lastError = timeoutErr;
          if (
            isIdempotent &&
            timeoutRetriesUsed < 1 &&
            attempt < maxRetries &&
            !options.signal?.aborted
          ) {
            timeoutRetriesUsed += 1;
            console.warn(
              `[API] Request timed out on ${endpoint} (attempt ${attempt + 1}/${maxRetries + 1}), retrying with ${Math.max(timeoutMs, RETRY_TIMEOUT_MS)}ms timeout…`
            );
            continue;
          }
          throw timeoutErr;
        }

        lastError = err;
        const hasStatus =
          err instanceof Error &&
          typeof (err as Error & { status?: number }).status === "number";

        if (!this.isNetworkError(err) || hasStatus) {
          throw err;
        }

        if (attempt < maxRetries) {
          console.warn(
            `[API] Network error on ${endpoint} (attempt ${attempt + 1}/${maxRetries + 1}), retrying…`
          );
        }
      } finally {
        cleanup();
      }
    }

    throw lastError;
  }

  // ============ Prompt Endpoints ============

  async optimizePrompt(
    request: OptimizeRequest,
    signal?: AbortSignal
  ): Promise<OptimizeResponse> {
    return this.request<OptimizeResponse>(
      "/prompts/optimize",
      {
        method: "POST",
        body: JSON.stringify(request),
        signal,
      },
      true,
      0,
      LONG_TIMEOUT_MS
    );
  }

  async listAgents(): Promise<AgentsResponse> {
    return this.request<AgentsResponse>("/prompts/agents");
  }

  async analyzePrompt(
    request: OptimizeRequest,
    signal?: AbortSignal
  ): Promise<{
    prompt: string;
    goal: string;
    recommended_agent: string;
    confidence: number;
    reasoning: string;
  }> {
    return this.request(
      "/prompts/analyze-only",
      {
        method: "POST",
        body: JSON.stringify(request),
        signal,
      },
      true,
      0,
      LONG_TIMEOUT_MS
    );
  }

  // ============ Project Endpoints ============

  async createProject(name: string): Promise<Project> {
    return this.request<Project>("/projects", {
      method: "POST",
      body: JSON.stringify({ name }),
    });
  }

  async listProjects(): Promise<ProjectsResponse> {
    return this.request<ProjectsResponse>("/projects");
  }

  async getProject(projectId: string): Promise<Project> {
    return this.request<Project>(
      `/projects/${encodeURIComponent(projectId)}`
    );
  }

  async deleteProject(projectId: string): Promise<void> {
    await this.request(`/projects/${encodeURIComponent(projectId)}`, {
      method: "DELETE",
    });
  }

  async listProjectFiles(projectId: string): Promise<ProjectFilesResponse> {
    return this.request<ProjectFilesResponse>(
      `/projects/${encodeURIComponent(projectId)}/files`
    );
  }

  async deleteProjectFile(
    projectId: string,
    filename: string
  ): Promise<{ message: string; filename: string }> {
    return this.request(
      `/projects/${encodeURIComponent(projectId)}/files/${encodeURIComponent(
        filename
      )}`,
      { method: "DELETE" }
    );
  }

  async getPromptHistory(
    projectId: string,
    limit: number = 20
  ): Promise<PromptHistoryResponse> {
    return this.request<PromptHistoryResponse>(
      `/projects/${encodeURIComponent(projectId)}/history?limit=${limit}`
    );
  }

  async getHistory(
    limit: number = 10,
    projectId?: string | null
  ): Promise<PromptHistoryResponse> {
    let url = `/history?limit=${limit}`;
    if (projectId) {
      url += `&project_id=${encodeURIComponent(projectId)}`;
    }
    return this.request<PromptHistoryResponse>(url);
  }

  /** @deprecated Use getHistory() instead */
  async getGlobalPromptHistory(
    limit: number = 10
  ): Promise<PromptHistoryResponse> {
    return this.getHistory(limit);
  }

  async uploadContextFile(
    projectId: string,
    file: File,
    signal?: AbortSignal
  ): Promise<UploadContextResponse> {
    const formData = new FormData();
    formData.append("file", file);

    return this.request<UploadContextResponse>(
      `/projects/${encodeURIComponent(projectId)}/upload`,
      {
        method: "POST",
        body: formData,
        signal,
      },
      true,
      0,
      LONG_TIMEOUT_MS
    );
  }

  // ============ Health Check ============

  async healthCheck(signal?: AbortSignal): Promise<HealthResponse> {
    const url = `${API_BASE_URL.replace(/\/api\/v1$/, "")}/health`;
    const {
      signal: requestSignal,
      didTimeout,
      cleanup,
    } = this.createRequestSignal(DEFAULT_TIMEOUT_MS, signal);
    try {
      const response = await fetch(url, { signal: requestSignal });
      if (!response.ok) {
        throw new Error(`Health check failed: ${response.status}`);
      }
      return response.json();
    } catch (err) {
      if (didTimeout()) {
        throw new Error(
          "Health check timed out. Please verify the backend is running."
        );
      }
      throw err;
    } finally {
      cleanup();
    }
  }

  // ============ Toolkit Endpoints (Shared Core Engine) ============

  async getToolkitStatus(): Promise<ToolkitStatus> {
    return this.request<ToolkitStatus>("/toolkit/status");
  }

  async lintPrompt(payload: {
    prompt: string;
    objective?: string;
    task_type?: string;
    declared_variables?: string[];
    context_text?: string;
  }): Promise<LintReport> {
    return this.request<LintReport>("/toolkit/lint", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async buildPrompt(
    payload: {
      requirements: PromptRequirements;
      refine_with_llm?: boolean;
      model_override?: string;
    },
    signal?: AbortSignal
  ): Promise<BuildPromptResult> {
    return this.request<BuildPromptResult>(
      "/toolkit/build",
      {
        method: "POST",
        body: JSON.stringify(payload),
        signal,
      },
      true,
      0,
      payload.refine_with_llm ? LONG_TIMEOUT_MS : DEFAULT_TIMEOUT_MS
    );
  }

  async improvePrompt(
    payload: {
      prompt: string;
      objective?: string;
      task_type?: string;
      constraints_to_preserve?: string[];
      declared_variables?: string[];
      context_text?: string;
      model_override?: string;
    },
    signal?: AbortSignal
  ): Promise<ImprovePromptResult> {
    return this.request<ImprovePromptResult>(
      "/toolkit/improve",
      {
        method: "POST",
        body: JSON.stringify(payload),
        signal,
      },
      true,
      0,
      LONG_TIMEOUT_MS
    );
  }

  async evaluatePrompt(
    payload: {
      prompt: string;
      objective?: string;
      rubric_id?: string;
      custom_rubric?: RubricDefinition;
      use_model?: boolean;
      model_override?: string;
      declared_variables?: string[];
      context_text?: string;
    },
    signal?: AbortSignal
  ): Promise<EvaluationResult> {
    return this.request<EvaluationResult>(
      "/toolkit/evaluate",
      {
        method: "POST",
        body: JSON.stringify(payload),
        signal,
      },
      true,
      0,
      payload.use_model === false ? DEFAULT_TIMEOUT_MS : LONG_TIMEOUT_MS
    );
  }

  async comparePrompts(
    payload: {
      candidates: Array<{ label: string; prompt: string }>;
      objective: string;
      rubric_id?: string;
      use_model_eval?: boolean;
      test_cases?: TestCase[];
      temperature?: number;
      max_tokens?: number;
    },
    signal?: AbortSignal
  ): Promise<ComparisonReport> {
    const usesLlm = Boolean(
      payload.use_model_eval ||
        (payload.test_cases && payload.test_cases.length > 0)
    );
    return this.request<ComparisonReport>(
      "/toolkit/compare",
      {
        method: "POST",
        body: JSON.stringify(payload),
        signal,
      },
      true,
      0,
      usesLlm ? LONG_TIMEOUT_MS : DEFAULT_TIMEOUT_MS
    );
  }

  async runTests(
    payload: {
      prompt: string;
      test_cases: TestCase[];
      prompt_label?: string;
      system_prompt?: string;
      temperature?: number;
      max_tokens?: number;
      model_override?: string;
    },
    signal?: AbortSignal
  ): Promise<TestRunReport> {
    return this.request<TestRunReport>(
      "/toolkit/test",
      {
        method: "POST",
        body: JSON.stringify(payload),
        signal,
      },
      true,
      0,
      LONG_TIMEOUT_MS
    );
  }

  async listRubrics(): Promise<{ rubrics: RubricDefinition[] }> {
    return this.request("/toolkit/rubrics");
  }

  async listTemplates(
    category?: string
  ): Promise<{ count: number; templates: PromptTemplate[] }> {
    const q = category ? `?category=${encodeURIComponent(category)}` : "";
    return this.request(`/toolkit/templates${q}`);
  }

  async renderTemplate(
    template_id: string,
    variables: Record<string, unknown>
  ): Promise<RenderedTemplateResult> {
    return this.request<RenderedTemplateResult>("/toolkit/templates/render", {
      method: "POST",
      body: JSON.stringify({ template_id, variables }),
    });
  }

  async listKnowledge(): Promise<{ documents: KnowledgeDocSummary[] }> {
    return this.request("/toolkit/knowledge");
  }

  async searchKnowledge(
    query: string
  ): Promise<{ query: string; results: KnowledgeDocSummary[] }> {
    return this.request(
      `/toolkit/knowledge?q=${encodeURIComponent(query)}&top_k=5`
    );
  }

  async getKnowledgeSources(): Promise<{ sources: KnowledgeSource[] }> {
    return this.request("/toolkit/knowledge/sources");
  }

  async getKnowledgeDoc(docId: string): Promise<KnowledgeDocument> {
    return this.request<KnowledgeDocument>(
      `/toolkit/knowledge/${encodeURIComponent(docId)}`
    );
  }
}

// ============ Toolkit Types ============

export interface ToolkitStatus {
  version: string;
  llm: { provider: string; model: string | null; base_url: string | null; configured: boolean };
  eval_llm: { provider: string; model: string | null; base_url: string | null; configured: boolean };
  test_llm: { provider: string; model: string | null; base_url: string | null; configured: boolean };
  supported_providers: Array<{ provider: string; default_base_url: string; default_model: string }>;
  vector_db_required: boolean;
}

export interface LintFinding {
  id: string;
  rule: string;
  severity: "critical" | "high" | "medium" | "low" | "info";
  kind: "issue" | "recommendation";
  location?: string | null;
  explanation: string;
  suggested_fix: string;
}

export interface LintReport {
  prompt_length_chars: number;
  estimated_tokens: number;
  word_count: number;
  detected_variables: string[];
  undefined_variables: string[];
  unused_declared_variables: string[];
  has_output_spec: boolean;
  has_constraints: boolean;
  has_examples: boolean;
  has_delimiters: boolean;
  has_role_or_context: boolean;
  has_error_handling: boolean;
  has_injection_risk: boolean;
  findings: LintFinding[];
  issue_count: number;
  recommendation_count: number;
  structural_score: number;
  evaluation_type: "deterministic";
}

export interface ExamplePair {
  input: string;
  output: string;
  explanation?: string | null;
}

export interface ToolDefinition {
  name: string;
  description: string;
  parameters?: string | null;
  when_to_use?: string | null;
  failure_behavior?: string | null;
}

export interface PromptRequirements {
  objective: string;
  task_description?: string;
  role?: string;
  background?: string;
  audience?: string;
  input_variables?: string[];
  tools?: ToolDefinition[];
  constraints?: string[];
  output_format?: string;
  examples?: ExamplePair[];
  success_criteria?: string[];
  failure_handling?: string;
  target_environment?: string;
  delimiter_style?: "markdown" | "xml";
  include_placeholders?: boolean;
}

export interface BuildPromptResult {
  prompt: string;
  sections_included: string[];
  estimated_tokens: number;
  lint_report: LintReport;
  used_llm_refinement: boolean;
  provider_metadata?: Record<string, unknown> | null;
}

export interface ImprovePromptResult {
  original_prompt: string;
  optimized_prompt: string;
  objective: string;
  change_summary: string;
  changes_made: string[];
  diff: string;
  original_lint: LintReport;
  optimized_lint: LintReport;
  provider: string;
  model: string;
  assumptions: string[];
  token_delta: number;
  usage?: Record<string, number> | null;
}

export interface CriterionScore {
  criterion: string;
  score: number;
  max_score: number;
  judgment_type: "deterministic" | "model_judgment" | "hybrid";
  evidence: string;
  explanation: string;
}

export interface EvaluationResult {
  rubric_id: string;
  rubric_version: string;
  structural_score: number;
  model_score?: number | null;
  structural_criteria: CriterionScore[];
  model_criteria: CriterionScore[];
  model_summary?: string | null;
  lint_report: LintReport;
  provider?: string | null;
  model?: string | null;
  assumptions: string[];
  warning?: string | null;
}

export interface RubricDefinition {
  id: string;
  name: string;
  version: string;
  description: string;
  domain: string;
  criteria: Array<{ name: string; weight: number; description: string; judgment_type: string }>;
}

export interface TestCase {
  id: string;
  input_variables?: Record<string, unknown>;
  user_input?: string;
  expected_contains?: string[];
  expected_not_contains?: string[];
  expected_json?: boolean;
  description?: string | null;
}

export interface TestCaseResult {
  test_case_id: string;
  prompt_label: string;
  rendered_prompt: string;
  output?: string | null;
  latency_ms?: number | null;
  usage?: Record<string, number> | null;
  checks_passed: boolean;
  failed_checks: string[];
  error?: string | null;
}

export interface TestRunReport {
  provider: string;
  model: string;
  temperature: number;
  max_tokens?: number | null;
  total_cases: number;
  passed_cases: number;
  failed_cases: number;
  error_cases: number;
  pass_rate: number;
  avg_latency_ms?: number | null;
  total_tokens?: number | null;
  results: TestCaseResult[];
  notes: string[];
}

export interface ComparisonReport {
  objective: string;
  rubric_id: string;
  rubric_version: string;
  comparison_mode: "structural" | "structural_and_execution";
  candidates: Array<{
    label: string;
    structural_score: number;
    model_score?: number | null;
    issue_count: number;
    recommendation_count: number;
    estimated_tokens: number;
    pass_rate?: number | null;
    avg_latency_ms?: number | null;
    total_tokens?: number | null;
    strengths: string[];
    weaknesses: string[];
  }>;
  recommended_label?: string | null;
  recommendation_reason: string;
  test_runs?: TestRunReport[];
  limitations: string[];
}

export interface PromptTemplate {
  id: string;
  name: string;
  category: string;
  version: string;
  description: string;
  intended_use: string;
  variables: Array<{
    name: string;
    type: string;
    required: boolean;
    description: string;
    default?: unknown;
  }>;
  template: string;
  example_variables: Record<string, unknown>;
  expected_output_format: string;
}

export interface RenderedTemplateResult {
  template_id: string;
  template_version: string;
  rendered_prompt: string;
  variables_used: Record<string, unknown>;
  missing_optional_variables: string[];
  lint_report: LintReport;
}

export interface KnowledgeDocSummary {
  id: string;
  title: string;
  category: string;
  uri: string;
  summary: string;
  last_verified: string;
  score?: number;
}

export interface KnowledgeDocument {
  id: string;
  title: string;
  category:
    | "foundational"
    | "techniques"
    | "evaluation"
    | "security"
    | "provider_specific"
    | "context_engineering"
    | "tool_calling";
  uri: string;
  summary: string;
  content: string;
  last_verified: string;
}

export interface KnowledgeSource {
  id: string;
  name: string;
  url: string;
  source_type: string;
  date_published?: string | null;
  last_verified: string;
  sections: string[];
  claims: string[];
}

export const api = new ApiClient();
