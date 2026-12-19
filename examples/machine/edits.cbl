       >>SOURCE FORMAT FREE
*> machine backend: numeric-edited pictures (Z, floating - and $, *, CR, trailing -, insertion /)
IDENTIFICATION DIVISION.
PROGRAM-ID. EPROBE.
DATA DIVISION.
WORKING-STORAGE SECTION.
01 A PIC Z(8)9.
01 B PIC -(19)9.
01 C PIC ZZZ9.
01 D PIC $$$,$$9.99.

01 F PIC ZZ.ZZ.
01 G PIC ***9.
01 H PIC 9(4)CR.
01 I PIC ZZ9-.
01 J PIC 99/99/99.
01 N PIC S9(9) BINARY.
01 Z PIC 9(4) VALUE 0.
01 K PIC 99 VALUE 0.
PROCEDURE DIVISION.
    PERFORM VARYING K FROM 1 BY 1 UNTIL K > 6
      EVALUATE K
        WHEN 1 MOVE 0 TO N
        WHEN 2 MOVE 5 TO N
        WHEN 3 MOVE -42 TO N
        WHEN 4 MOVE 123456 TO N
        WHEN 5 MOVE -7 TO N
        WHEN 6 MOVE 1000 TO N
      END-EVALUATE
      MOVE N TO A B C D F G H I J
      DISPLAY "[" A "][" B "][" C "][" D "][" F "][" G "][" H "][" I "][" J "]"
    END-PERFORM
    STOP RUN.
