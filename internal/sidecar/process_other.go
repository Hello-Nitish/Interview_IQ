//go:build !windows

package sidecar

import "os/exec"

func hideConsole(*exec.Cmd) {}

func bindToParent(*exec.Cmd) error { return nil }
