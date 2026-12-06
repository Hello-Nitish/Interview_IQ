package sidecar

import (
	"crypto/rand"
	"encoding/hex"
	"fmt"
	"log"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"sync"
	"time"
)

// startupTimeout bounds how long Start waits for the sidecar's /health endpoint.
// It is a variable so tests can exercise the timeout path quickly.
var startupTimeout = 15 * time.Second

// healthClient bounds each readiness probe so one hung connection cannot use up the whole wait.
var healthClient = &http.Client{Timeout: 2 * time.Second}

// Manager handles the lifecycle of the Python DirectML sidecar subprocess.
type Manager struct {
	pythonPath string
	port       int
	token      string
	cmd        *exec.Cmd
	client     *Client
	mu         sync.Mutex
	isRunning  bool
}

// NewManager initializes a sidecar process manager.
func NewManager(pythonPath string, port int) *Manager {
	if pythonPath == "" {
		// Auto-detect project virtualenv on Windows
		cwd, err := os.Getwd()
		if err == nil {
			venvPython := filepath.Join(cwd, ".venv", "Scripts", "python.exe")
			if _, err := os.Stat(venvPython); err == nil {
				pythonPath = venvPython
			}
		}
		if pythonPath == "" {
			pythonPath = "python"
		}
	}

	return &Manager{
		pythonPath: pythonPath,
		port:       port,
	}
}

// generateSecureToken creates a 32-byte cryptographically secure hex string.
// It returns an error rather than a guessable fallback: a predictable token would
// make the sidecar's API reachable by any local process.
func generateSecureToken() (string, error) {
	bytes := make([]byte, 32)
	if _, err := rand.Read(bytes); err != nil {
		return "", fmt.Errorf("cannot read random bytes for sidecar token: %w", err)
	}
	return hex.EncodeToString(bytes), nil
}

// findFreePort locates an available TCP port on localhost.
func findFreePort() (int, error) {
	addr, err := net.ResolveTCPAddr("tcp", "127.0.0.1:0")
	if err != nil {
		return 0, err
	}
	l, err := net.ListenTCP("tcp", addr)
	if err != nil {
		return 0, err
	}
	defer l.Close()
	return l.Addr().(*net.TCPAddr).Port, nil
}

// probeHealth reports whether one /health request returns 200. The body is always closed.
func probeHealth(healthURL string) bool {
	resp, err := healthClient.Get(healthURL)
	if err != nil {
		return false
	}
	defer resp.Body.Close()
	return resp.StatusCode == http.StatusOK
}

// waitForHealth polls healthURL until it returns 200 or the timeout passes.
func waitForHealth(healthURL string, timeout time.Duration) error {
	deadline := time.Now().Add(timeout)
	for time.Now().Before(deadline) {
		if probeHealth(healthURL) {
			return nil
		}
		time.Sleep(500 * time.Millisecond)
	}
	return fmt.Errorf("sidecar failed to respond on %s within %s", healthURL, timeout)
}

// Start spawns the Python sidecar and waits for /health readiness.
func (m *Manager) Start() error {
	m.mu.Lock()
	defer m.mu.Unlock()

	if m.isRunning {
		return nil
	}

	if m.port <= 0 {
		if freePort, err := findFreePort(); err == nil {
			m.port = freePort
		} else {
			m.port = 8000
		}
	}

	token, err := generateSecureToken()
	if err != nil {
		return err
	}
	m.token = token
	baseURL := fmt.Sprintf("http://127.0.0.1:%d", m.port)

	log.Printf("[SidecarManager] Spawning Python DirectML Sidecar on %s with Python: %s", baseURL, m.pythonPath)

	cmd := exec.Command(m.pythonPath, "-m", "sidecar.server",
		"--host", "127.0.0.1",
		"--port", fmt.Sprintf("%d", m.port),
	)
	// The token travels in the environment, not argv, so other local processes cannot read it
	// from the process command line.
	cmd.Env = append(os.Environ(), "INTERVIEWIQ_TOKEN="+m.token)

	// Pipe output for logging
	cmd.Stdout = os.Stdout
	cmd.Stderr = os.Stderr

	if err := cmd.Start(); err != nil {
		return fmt.Errorf("failed to start Python sidecar: %w", err)
	}
	// Reap the child when it exits so it never lingers as a zombie process.
	go func() { _ = cmd.Wait() }()

	m.cmd = cmd
	m.isRunning = true
	m.client = NewClient(baseURL, m.token)

	if err := waitForHealth(baseURL+"/health", startupTimeout); err != nil {
		// Still holding m.mu here, so use the unlocked stop path.
		_ = m.stopLocked()
		return err
	}

	log.Printf("[SidecarManager] Sidecar is healthy and ready on %s", baseURL)
	return nil
}

// Stop gracefully terminates the Python sidecar.
func (m *Manager) Stop() error {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.stopLocked()
}

// stopLocked kills the sidecar process. The caller must hold m.mu.
func (m *Manager) stopLocked() error {
	if !m.isRunning || m.cmd == nil || m.cmd.Process == nil {
		return nil
	}

	log.Println("[SidecarManager] Stopping Python DirectML sidecar process...")
	err := m.cmd.Process.Kill()
	m.isRunning = false
	return err
}

// GetClient returns the authenticated HTTP client for calling sidecar APIs.
func (m *Manager) GetClient() *Client {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.client
}

// GetPort returns the active port.
func (m *Manager) GetPort() int {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.port
}
