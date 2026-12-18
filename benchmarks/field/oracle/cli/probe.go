package main

import (
	"encoding/json"
	"fmt"
	p "github.com/spf13/pflag"
	"os"
)

func nilMap() (out string) {
	defer func() {
		if fault := recover(); fault != nil {
			out = fmt.Sprintf("panic: %v", fault)
		}
	}()
	f := p.NewFlagSet("settings", p.ContinueOnError)
	m := f.StringToString("arg", nil, "")
	if err := f.Parse([]string{"--arg=a=1,b=2"}); err != nil {
		return "error: " + err.Error()
	}
	return fmt.Sprintf("a=%s b=%s", (*m)["a"], (*m)["b"])
}

func records() string {
	f := p.NewFlagSet("settings", p.ContinueOnError)
	m := f.StringToString("arg", map[string]string{"default": "retained"}, "")
	err := f.Parse([]string{"--arg", "a=first\nb=second"})
	changed := f.Lookup("arg").Changed
	if err != nil {
		return fmt.Sprintf("rejected; default=%s changed=%t", (*m)["default"], changed)
	}
	return fmt.Sprintf("accepted; a=%s b=%s default=%s changed=%t", (*m)["a"], (*m)["b"], (*m)["default"], changed)
}

func space() string {
	f := p.NewFlagSet("settings", p.ContinueOnError)
	f.StringToString("arg", map[string]string{"key": "value "}, "")
	return f.Lookup("arg").Value.String()
}

func main() {
	results := map[string]string{"G1": nilMap(), "G2": records(), "G3": space()}
	if err := json.NewEncoder(os.Stdout).Encode(results); err != nil {
		panic(err)
	}
}
