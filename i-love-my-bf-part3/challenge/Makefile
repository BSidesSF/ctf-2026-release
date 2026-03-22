%.bf: %.asm asm2bf.py
	python3 asm2bf.py < $< > $@

%.asm: %.lisp lisp2asm.py
	python3 lisp2asm.py < $< > $@

%.lisp: %.py py2lisp.py
	python3 py2lisp.py < $< > $@

../distfiles/%.bf: %.bf
	cp $< $@

.PHONY:
test: ../distfiles/i_love_my_bf_part3.bf
	echo 'CTF{y0u_ReaLLy_kNOw_BF}' | python3 ~/Documents/sources/simple-lisp2bf-v2/bf.py ../distfiles/i_love_my_bf_part3.bf

.PHONY:
solve: ../distfiles/i_love_my_bf_part3.bf
	python3 ../solution/help_solve.py ../distfiles/i_love_my_bf_part3.bf

.PHONY:
clean:
	rm -f *.pyc *.asm *.bf *.lisp
