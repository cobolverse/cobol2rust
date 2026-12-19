       >>SOURCE FORMAT FREE
*> machine backend: subscripts and reference modification with division (GnuCOBOL truncates each step)
IDENTIFICATION DIVISION.
PROGRAM-ID. DPROBE.
DATA DIVISION.
WORKING-STORAGE SECTION.
01 T PIC X(20) VALUE "ABCDEFGHIJKLMNOPQRST".
01 A PIC 9(4) VALUE 7.
01 B BINARY-LONG VALUE 7.
01 B8 BINARY-DOUBLE VALUE 7.
01 P PIC S9(9) COMP-3 VALUE 7.
01 TB.
   05 E PIC X OCCURS 20.
PROCEDURE DIVISION.
    MOVE T TO TB
    DISPLAY "sub  " E(A / 2 * 2) E(B / 2 * 2) E(B8 / 2 * 2) E(P / 2 * 2)
    DISPLAY "rm   " T(A / 2 * 2:1) T(B / 2 * 2:1) T(B8 / 2 * 2:1) T(P / 2 * 2:1)
    DISPLAY "len  " T(1:A / 2 * 2) "|" T(1:B / 2 * 2) "|" T(1:B8 / 2 * 2) "|" T(1:P / 2 * 2)
    DISPLAY "mix  " T(A * 3 / 2:1) T(B * 3 / 2:1) T(B / 2 + B / 2:1) T((B + 1) / 2 * 2:1)
    STOP RUN.
