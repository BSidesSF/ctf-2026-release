## `freeflag` -- a FAT16 filesystem with the flag hidden in the free space

The `freeflag.bin` is a FAT16 filesystem:
```
$ file freeflag.bin
freeflag.bin: DOS/MBR boot sector, code offset 0x3c+2, OEM-ID "freeflag", sectors/cluster 4, reserved sectors 4, root entries 512, sectors 32768 (volumes <=32 MB), Media descriptor 0xf8, sectors/FAT 32, sectors/track 32, serial number 0x234e675e, label: "FREESPACE  ", FAT (16 bit)
```

Notice the label "FREESPACE". This is a hint that perhaps we should look at the free space.

Mounting:
```
$ sudo mount -o loop freeflag.bin mpoint/
```

No flag here:
```
$ ls mpoint/
ad.png  bq.png  dk.png      gl.png  jo.png  mg.png  nz.png  si.png  tz.png
ae.png  br.png  dm.png      gm.png  jp.png  mh.png  om.png  sj.png  ua.png
af.png  bs.png  do.png      gn.png  ke.png  mk.png  pa.png  sk.png  ug.png
ag.png  bt.png  dz.png      gp.png  kg.png  ml.png  pe.png  sl.png  um.png
ai.png  bv.png  ec.png      gq.png  kh.png  mm.png  pf.png  sm.png  us.png
al.png  bw.png  ee.png      gr.png  ki.png  mn.png  pg.png  sn.png  uy.png
am.png  by.png  eg.png      gs.png  km.png  mo.png  ph.png  so.png  uz.png
ao.png  bz.png  eh.png      gt.png  kn.png  mp.png  pk.png  sr.png  va.png
aq.png  ca.png  er.png      gu.png  kp.png  mq.png  pl.png  ss.png  vc.png
ar.png  cc.png  es.png      gw.png  kr.png  mr.png  pm.png  st.png  ve.png
as.png  cd.png  et.png      gy.png  kw.png  ms.png  pn.png  sv.png  vg.png
at.png  cf.png  fi.png      hk.png  ky.png  mt.png  pr.png  sx.png  vi.png
au.png  cg.png  fj.png      hm.png  kz.png  mu.png  ps.png  sy.png  vn.png
aw.png  ch.png  fk.png      hn.png  la.png  mv.png  pt.png  sz.png  vu.png
ax.png  ci.png  fm.png      hr.png  lb.png  mw.png  pw.png  tc.png  wf.png
az.png  ck.png  fo.png      ht.png  lc.png  mx.png  py.png  td.png  ws.png
ba.png  cl.png  fr.png      hu.png  li.png  my.png  qa.png  tf.png  xk.png
bb.png  cm.png  ga.png      id.png  lk.png  mz.png  re.png  tg.png  ye.png
bd.png  cn.png  gb-eng.png  ie.png  lr.png  na.png  ro.png  th.png  yt.png
be.png  co.png  gb-nir.png  il.png  ls.png  nc.png  rs.png  tj.png  za.png
bf.png  cr.png  gb-sct.png  im.png  lt.png  ne.png  ru.png  tk.png  zm.png
bg.png  cu.png  gb-wls.png  in.png  lu.png  nf.png  rw.png  tl.png  zw.png
bh.png  cv.png  gb.png      io.png  lv.png  ng.png  sa.png  tm.png
bi.png  cw.png  gd.png      iq.png  ly.png  ni.png  sb.png  tn.png
bj.png  cx.png  ge.png      ir.png  ma.png  nl.png  sc.png  to.png
bl.png  cy.png  gf.png      is.png  mc.png  no.png  sd.png  tr.png
bm.png  cz.png  gg.png      it.png  md.png  np.png  se.png  tt.png
bn.png  de.png  gh.png      je.png  me.png  nr.png  sg.png  tv.png
bo.png  dj.png  gi.png      jm.png  mf.png  nu.png  sh.png  tw.png
```

Checking on the free space:
```
$ df mpoint/
Filesystem     1K-blocks  Used Available Use% Mounted on
/dev/loop0         16334  5190     11144  32% /tmp/mpoint
```

The `blkls` tool that come with [The Sleuth Kit](https://www.sleuthkit.org/) will solve this challenge automatically:
```
$ blkls -f fat freeflag.bin > out.bin
```

Which is our flag:
```
$ file out.bin
out.bin: PNG image data, 1536 x 1024, 8-bit/color RGB, non-interlaced
```

However, I didn't know about `blkls` while building the challenge. Since to make this challenge I had to build a FAT parsing tool, and it turned out way simpler than expected, the intended solution to the challenge was for players to do the same.

See `freespace.py` which parses the FAT and lists the free FAT clusters. Then `copy_from_free.py` takes in that list and can write the free clusters out to a file.

```
$ ./freespace.py freeflag.bin | head -n 50
Image: freeflag.bin
FAT type: FAT16
Bytes/sector: 512
Sectors/cluster: 4
Cluster size: 2048 bytes
Data clusters: 8167
Free blocks (clusters): 5572
Total free space: 11411456 bytes (10.88 MiB)

Free block list (cluster numbers):
  cluster=2 sector=100 offset=0xc800
  cluster=2598 sector=10484 offset=0x51e800
  cluster=2599 sector=10488 offset=0x51f000
  cluster=2600 sector=10492 offset=0x51f800
  cluster=2601 sector=10496 offset=0x520000
  cluster=2602 sector=10500 offset=0x520800
  cluster=2603 sector=10504 offset=0x521000
  cluster=2604 sector=10508 offset=0x521800
  cluster=2605 sector=10512 offset=0x522000
  cluster=2606 sector=10516 offset=0x522800
  cluster=2607 sector=10520 offset=0x523000
  cluster=2608 sector=10524 offset=0x523800
  cluster=2609 sector=10528 offset=0x524000
  cluster=2610 sector=10532 offset=0x524800
  cluster=2611 sector=10536 offset=0x525000
  cluster=2612 sector=10540 offset=0x525800
  cluster=2613 sector=10544 offset=0x526000
  cluster=2614 sector=10548 offset=0x526800
  cluster=2615 sector=10552 offset=0x527000
  cluster=2616 sector=10556 offset=0x527800
  cluster=2617 sector=10560 offset=0x528000
  cluster=2618 sector=10564 offset=0x528800
  cluster=2619 sector=10568 offset=0x529000
  cluster=2620 sector=10572 offset=0x529800
  cluster=2621 sector=10576 offset=0x52a000
  cluster=2622 sector=10580 offset=0x52a800
  cluster=2623 sector=10584 offset=0x52b000
  cluster=2624 sector=10588 offset=0x52b800
  cluster=2625 sector=10592 offset=0x52c000
  cluster=2626 sector=10596 offset=0x52c800
  cluster=2627 sector=10600 offset=0x52d000
  cluster=2628 sector=10604 offset=0x52d800
  cluster=2629 sector=10608 offset=0x52e000
  cluster=2630 sector=10612 offset=0x52e800
  cluster=2631 sector=10616 offset=0x52f000
  cluster=2632 sector=10620 offset=0x52f800
  cluster=2633 sector=10624 offset=0x530000
  cluster=2634 sector=10628 offset=0x530800
  cluster=2635 sector=10632 offset=0x531000
  cluster=2636 sector=10636 offset=0x531800
```

And to solve:
```
$ ./freespace.py freeflag.bin | ./copy_from_free.py freeflag.bin flag.bin
Image: freeflag.bin
Output: flag.bin
Bytes copied: 11411456
Blocks read: 5572
Cluster size: 2048
```

Which also produces our flag:
```
$ file flag.bin
flag.bin: PNG image data, 1536 x 1024, 8-bit/color RGB, non-interlaced
```
