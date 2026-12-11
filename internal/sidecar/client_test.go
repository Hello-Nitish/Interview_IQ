package sidecar

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestClientSendsBearerTokenAndDecodesJSON(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if got := r.Header.Get("Authorization"); got != "Bearer tok-123" {
			w.WriteHeader(http.StatusUnauthorized)
			w.Write([]byte(`{"error":"bad token"}`))
			return
		}
		w.Write([]byte(`{"status":"ok"}`))
	}))
	defer srv.Close()

	res, err := NewClient(srv.URL, "tok-123").GetHealth()
	if err != nil {
		t.Fatalf("GetHealth: %v", err)
	}
	if res["status"] != "ok" {
		t.Fatalf("status = %v, want ok", res["status"])
	}
}

func TestClientReportsHTTPErrorWithServerMessage(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusUnauthorized)
		w.Write([]byte(`{"error":"Unauthorized: Missing Bearer Token"}`))
	}))
	defer srv.Close()

	_, err := NewClient(srv.URL, "").ListSessions()
	if err == nil {
		t.Fatal("expected an error for HTTP 401")
	}
	if !strings.Contains(err.Error(), "HTTP 401") || !strings.Contains(err.Error(), "Missing Bearer Token") {
		t.Fatalf("error %q does not carry status and server message", err)
	}
}

// Regression: a session id was placed in the URL unescaped, so '/', '?' or '#' could change which
// route the request reached.
func TestLoadSessionEscapesSessionID(t *testing.T) {
	var gotPath string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		gotPath = r.URL.EscapedPath()
		w.Write([]byte(`{}`))
	}))
	defer srv.Close()

	if _, err := NewClient(srv.URL, "").LoadSession("a/../b?x=1#frag"); err != nil {
		t.Fatalf("LoadSession: %v", err)
	}
	want := "/api/sessions/a%2F..%2Fb%3Fx=1%23frag"
	if gotPath != want {
		t.Fatalf("escaped path = %q, want %q", gotPath, want)
	}
}
