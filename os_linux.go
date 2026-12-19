package main

import "errors"
import "os/exec"

func silent(cmd *exec.Cmd) {}

func launch(s string)         { select {} }
func media(i int) error       { return errors.New("Windows only") }
func input(x Input) error     { return errors.New("Windows only") }
func chord(keys ...int) error { return errors.New("Windows only") }

func bootFailure(s string) { panic(s) }

func openTarget(string) error { return errors.New("Windows only") }
func openSpotify() error      { return errors.New("Windows only") }
