// Command ruribot-mcp is RuriBot's MCP server for Hermes (ADR 0005). Hermes starts it and talks to it
// over stdio, so it opens no port. Settings come from the environment (never from git):
//
//	RURIBOT_APP_URL        the app, e.g. https://<project>.vercel.app (https; plain http only to localhost)
//	RURIBOT_USERNAME       the demo officer account made for Hermes (e.g. hermes-demo)
//	RURIBOT_PASSWORD       its password
//	RURIBOT_MCP_AUDIT_LOG  where every call is logged (default ~/.ruribot-mcp/audit.jsonl)
//
// Diagnostics go to stderr; stdout carries only the protocol.
package main

import (
	"context"
	"fmt"
	"os"
	"os/signal"
	"path/filepath"
)

func main() {
	audit := os.Getenv("RURIBOT_MCP_AUDIT_LOG")
	if audit == "" {
		home, err := os.UserHomeDir()
		if err != nil {
			fmt.Fprintln(os.Stderr, "ruribot-mcp: set RURIBOT_MCP_AUDIT_LOG:", err)
			os.Exit(2)
		}
		audit = filepath.Join(home, ".ruribot-mcp", "audit.jsonl")
	}
	s, err := NewServer(Config{
		AppURL:    os.Getenv("RURIBOT_APP_URL"),
		Username:  os.Getenv("RURIBOT_USERNAME"),
		Password:  os.Getenv("RURIBOT_PASSWORD"),
		AuditPath: audit,
	})
	if err != nil {
		fmt.Fprintln(os.Stderr, "ruribot-mcp:", err)
		os.Exit(2)
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
	defer stop()
	if err := s.Serve(ctx, os.Stdin, os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, "ruribot-mcp:", err)
		os.Exit(1)
	}
}
