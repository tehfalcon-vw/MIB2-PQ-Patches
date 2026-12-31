SECTIONS {
  . = 0x80596000;
  .text : {
    *(.entry)
    *(.text*)
    *(.rodata*)
  }
}
