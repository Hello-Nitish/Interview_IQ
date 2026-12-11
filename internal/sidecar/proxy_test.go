package sidecar

import (
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// fakeRunning marks a manager as running against a stand-in sidecar, without starting Python.
func fakeRunning(base string) *Manager {
	m := NewManager("python", 0)
	m.isRunning = true
	m.baseURL = base
	return m
}

func get(t *testing.T, h http.Handler, method, path string, header http.Header, body string) *httptest.ResponseRecorder {
	t.Helper()
	req := httptest.NewRequest(method, path, strings.NewReader(body))
	for k, v := range header {
		req.Header[k] = v
	}
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	return rec
}

func TestHandlerForwardsToTheSidecarAndKeepsTheAuthorizationHeader(t *testing.T) {
	var gotPath, gotAuth, gotOrigin, gotBody string
	sidecar := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		b, _ := io.ReadAll(r.Body)
		gotPath, gotAuth, gotOrigin, gotBody = r.URL.Path, r.Header.Get("Authorization"), r.Header.Get("Origin"), string(b)
		w.Write([]byte("from sidecar"))
	}))
	defer sidecar.Close()

	fallback := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.Write([]byte("fallback")) })
	h := fakeRunning(sidecar.URL).Handler(fallback)

	rec := get(t, h, "POST", "/api/pipeline/onboard",
		http.Header{"Authorization": {"Bearer tok"}, "Origin": {"http://wails.localhost"}}, `{"a":1}`)
	if rec.Body.String() != "from sidecar" {
		t.Fatalf("body = %q, want the sidecar's answer", rec.Body.String())
	}
	if gotPath != "/api/pipeline/onboard" || gotAuth != "Bearer tok" || gotBody != `{"a":1}` {
		t.Fatalf("sidecar saw path=%q auth=%q body=%q", gotPath, gotAuth, gotBody)
	}
	if gotOrigin != "" {
		t.Fatalf("the window's Origin header leaked to the sidecar: %q", gotOrigin)
	}
}

func TestHandlerServesTheIndexPageFromTheSidecarSoItCarriesTheToken(t *testing.T) {
	sidecar := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/" {
			w.Write([]byte("<head><script>window.IQ_API_TOKEN = \"abc\";</script></head>"))
			return
		}
		http.NotFound(w, r)
	}))
	defer sidecar.Close()
	h := fakeRunning(sidecar.URL).Handler(http.NotFoundHandler())
	rec := get(t, h, "GET", "/", nil, "")
	if !strings.Contains(rec.Body.String(), "IQ_API_TOKEN") {
		t.Fatalf("the page did not come through the sidecar: %q", rec.Body.String())
	}
}

func TestHandlerFallsBackToEmbeddedFilesBeforeTheSidecarIsUp(t *testing.T) {
	fallback := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.Write([]byte("embedded ui")) })
	h := NewManager("python", 0).Handler(fallback) // never started
	if body := get(t, h, "GET", "/", nil, "").Body.String(); body != "embedded ui" {
		t.Fatalf("body = %q, want the fallback", body)
	}
}

func TestHandlerReportsAnUnreachableSidecarAsBadGatewayNotAPanic(t *testing.T) {
	dead := httptest.NewServer(http.NotFoundHandler())
	url := dead.URL
	dead.Close() // nothing listens there any more
	rec := get(t, fakeRunning(url).Handler(http.NotFoundHandler()), "GET", "/api/sessions", nil, "")
	if rec.Code != http.StatusBadGateway {
		t.Fatalf("status = %d, want 502", rec.Code)
	}
	if !strings.Contains(rec.Body.String(), "not responding") {
		t.Fatalf("message = %q", rec.Body.String())
	}
}

func TestBaseURLIsEmptyUntilRunning(t *testing.T) {
	m := NewManager("python", 0)
	m.baseURL = "http://127.0.0.1:1"
	if m.BaseURL() != "" {
		t.Fatal("BaseURL must be empty while the manager is not running")
	}
	m.isRunning = true
	if m.BaseURL() == "" {
		t.Fatal("BaseURL must be set once running")
	}
}

func envValue(env []string, key string) string {
	for _, kv := range env {
		if strings.HasPrefix(kv, key+"=") {
			return strings.TrimPrefix(kv, key+"=")
		}
	}
	return ""
}

func TestResolveLaunchUsesPythonWhenNoBundledSidecar(t *testing.T) {
	spec := resolveLaunch(t.TempDir(), "py.exe", 8123, "tok", `C:\data`)
	if spec.bundled || spec.path != "py.exe" {
		t.Fatalf("spec = %+v, want the python interpreter", spec)
	}
	if strings.Join(spec.args, " ") != "-m sidecar.server --host 127.0.0.1 --port 8123" {
		t.Fatalf("args = %v", spec.args)
	}
	if envValue(spec.env, "INTERVIEWIQ_TOKEN") != "tok" {
		t.Fatal("token must be passed in the environment")
	}
	for _, a := range spec.args {
		if a == "tok" {
			t.Fatal("token must not appear on the command line")
		}
	}
	// Running from source keeps the project's own data folder.
	if envValue(spec.env, "INTERVIEWIQ_DB_PATH") != os.Getenv("INTERVIEWIQ_DB_PATH") {
		t.Fatal("a source run must not redirect the database")
	}
}

func TestResolveLaunchPrefersTheBundledSidecarAndMovesDataToTheUserFolder(t *testing.T) {
	dir := t.TempDir()
	if err := os.MkdirAll(filepath.Join(dir, "sidecar"), 0o755); err != nil {
		t.Fatal(err)
	}
	exe := filepath.Join(dir, "sidecar", "sidecar.exe")
	if err := os.WriteFile(exe, []byte("x"), 0o755); err != nil {
		t.Fatal(err)
	}
	data := filepath.Join(dir, "userdata")
	spec := resolveLaunch(dir, "py.exe", 8123, "tok", data)
	if !spec.bundled || spec.path != exe {
		t.Fatalf("spec = %+v, want the bundled sidecar", spec)
	}
	if strings.Join(spec.args, " ") != "--host 127.0.0.1 --port 8123" {
		t.Fatalf("args = %v", spec.args)
	}
	if envValue(spec.env, "INTERVIEWIQ_DB_PATH") != filepath.Join(data, "interviewiq.db") ||
		envValue(spec.env, "INTERVIEWIQ_SESSIONS_DIR") != filepath.Join(data, "sessions") {
		t.Fatalf("data paths not set: %v", spec.env)
	}
}

func TestUserDataDirUsesLocalAppData(t *testing.T) {
	t.Setenv("LOCALAPPDATA", `C:\Users\x\AppData\Local`)
	if got := userDataDir(); got != filepath.Join(`C:\Users\x\AppData\Local`, "InterviewIQ") {
		t.Fatalf("userDataDir = %q", got)
	}
}
