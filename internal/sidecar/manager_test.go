package sidecar

import (
	"encoding/hex"
	"net/http"
	"net/http/httptest"
	"os"
	"testing"
	"time"
)

func TestGenerateSecureTokenIsRandomHex(t *testing.T) {
	a, err := generateSecureToken()
	if err != nil {
		t.Fatalf("generateSecureToken: %v", err)
	}
	b, err := generateSecureToken()
	if err != nil {
		t.Fatalf("generateSecureToken: %v", err)
	}
	if len(a) != 64 {
		t.Fatalf("token length = %d, want 64 hex chars", len(a))
	}
	if _, err := hex.DecodeString(a); err != nil {
		t.Fatalf("token is not hex: %v", err)
	}
	if a == b {
		t.Fatal("two tokens were identical; token source is not random")
	}
}

func TestWaitForHealthReturnsWhenReady(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusOK)
	}))
	defer srv.Close()

	if err := waitForHealth(srv.URL+"/health", 3*time.Second); err != nil {
		t.Fatalf("waitForHealth on a healthy server: %v", err)
	}
}

func TestWaitForHealthTimesOutOnUnhealthyServer(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusServiceUnavailable)
	}))
	defer srv.Close()

	start := time.Now()
	err := waitForHealth(srv.URL+"/health", 700*time.Millisecond)
	if err == nil {
		t.Fatal("waitForHealth returned nil for a server that never reports healthy")
	}
	if elapsed := time.Since(start); elapsed > 5*time.Second {
		t.Fatalf("waitForHealth ran for %s, far past its 700ms timeout", elapsed)
	}
}

// Regression: Start held m.mu and then called Stop, which locked m.mu again. A sidecar that never
// became healthy therefore hung Start forever instead of returning an error.
func TestStartReturnsErrorInsteadOfDeadlockingWhenSidecarNeverStarts(t *testing.T) {
	oldTimeout := startupTimeout
	startupTimeout = 1 * time.Second
	defer func() { startupTimeout = oldTimeout }()

	// The test binary itself is the "python" here. It rejects the unknown -m flag and exits at once,
	// so /health never answers and Start must give up on its timeout.
	freePort, err := findFreePort()
	if err != nil {
		t.Fatalf("findFreePort: %v", err)
	}
	m := NewManager(os.Args[0], freePort)

	done := make(chan error, 1)
	go func() { done <- m.Start() }()

	select {
	case err := <-done:
		if err == nil {
			t.Fatal("Start returned nil although the sidecar never became healthy")
		}
	case <-time.After(10 * time.Second):
		t.Fatal("Start did not return: it is deadlocked on the timeout path")
	}
}

func TestStartFailsCleanlyForMissingInterpreter(t *testing.T) {
	m := NewManager("does-not-exist-interviewiq-python", 0)
	if err := m.Start(); err == nil {
		t.Fatal("Start succeeded with a missing interpreter")
	}
	if m.GetClient() != nil {
		t.Fatal("client was set even though the sidecar never started")
	}
}
