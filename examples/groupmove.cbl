       IDENTIFICATION DIVISION.
       PROGRAM-ID. GROUPMOVE.
      * cobol2rust#10: a group moved as a whole is an alphanumeric item
      * made of its fields' DISPLAY bytes, as a sender and as a receiver.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 G1.
           05 G1-A                 PIC X(2) VALUE "ab".
           05 G1-N                 PIC 9(2) VALUE 12.
       01 G2                       PIC X(6).
       01 G3.
           05 G3-A                 PIC X(4).
       01 SRC.
           05 S-T                  PIC X(3) VALUE "xyz".
           05 S-V                  PIC 9(2)V9 VALUE 4.5.
           05 S-K                  PIC 9 OCCURS 3.
       01 BIG                      PIC X(12) VALUE ALL "*".
       01 DST.
           05 D-A                  PIC X(2).
           05 D-N                  PIC 9(3).
           05 D-R                  PIC X(4).
       PROCEDURE DIVISION.
           MOVE G1 TO G2
           MOVE G1 TO G3
           DISPLAY "[" G2 "]" G3-A
           MOVE 7 TO S-K(2)
           MOVE SRC TO BIG
           DISPLAY "[" BIG "]"
           MOVE "QQ123ZZ" TO DST
           DISPLAY "[" D-A "][" D-N "][" D-R "]"
           MOVE DST TO G3
           DISPLAY "[" G3-A "]"
           STOP RUN.
