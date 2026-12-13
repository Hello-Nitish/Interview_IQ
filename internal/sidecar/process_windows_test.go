//go:build windows

package sidecar

import (
	"os/exec"
	"testing"

	"golang.org/x/sys/windows"
)

func TestEngineHasNoWindowAndBelongsToTheJob(t *testing.T) {
	cmd := exec.Command("cmd", "/c", "ping -n 3 127.0.0.1 >nul")
	hideConsole(cmd)
	if !cmd.SysProcAttr.HideWindow || cmd.SysProcAttr.CreationFlags&windows.CREATE_NO_WINDOW == 0 {
		t.Fatal("the engine would open a console window")
	}
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	defer func() { _ = cmd.Process.Kill(); _ = cmd.Wait() }()
	if err := bindToParent(cmd); err != nil {
		t.Fatalf("not bound to the parent's job: %v", err)
	}
}
