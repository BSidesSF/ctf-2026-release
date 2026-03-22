%.bf: %.asm asm2bf.py
	python3 asm2bf.py < $< > $@

%.asm: %.lisp lisp2asm.py
	python3 lisp2asm.py < $< > $@

%.lisp: %.py py2lisp.py
	python3 py2lisp.py < $< > $@

clean:
	rm -f *.pyc *.asm *.bf *.lisp
