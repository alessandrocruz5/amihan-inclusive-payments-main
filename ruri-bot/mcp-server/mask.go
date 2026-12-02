package main

// Hard rule 9, the same rule as the app's masking.py: every run of 9 or more digits (single spaces
// or dashes may sit between digits) keeps only its last 4 digits. "1234-5678-9012-3456" ->
// "XXXX-XXXX-XXXX-3456". Dates, amounts and record IDs (CIF-10001) are left alone.

const (
	maskMinDigits = 9
	maskKeep      = 4
)

func isDigit(b byte) bool { return b >= '0' && b <= '9' }

func maskNumbers(s string) string {
	out := []byte(s)
	for i := 0; i < len(s); {
		if !isDigit(s[i]) || (i > 0 && isDigit(s[i-1])) {
			i++
			continue
		}
		end, j := i, i
		for j < len(s) {
			if isDigit(s[j]) {
				j++
				end = j
			} else if (s[j] == ' ' || s[j] == '-') && j+1 < len(s) && isDigit(s[j+1]) {
				j++
			} else {
				break
			}
		}
		total := 0
		for k := i; k < end; k++ {
			if isDigit(s[k]) {
				total++
			}
		}
		if total >= maskMinDigits {
			seen := 0
			for k := i; k < end; k++ {
				if isDigit(s[k]) {
					seen++
					if seen <= total-maskKeep {
						out[k] = 'X'
					}
				}
			}
		}
		i = end
	}
	return string(out)
}
