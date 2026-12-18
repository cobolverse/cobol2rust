       IDENTIFICATION DIVISION.
       PROGRAM-ID. REFMOD.
      * cobol2rust#10: reference modification X(start:len) with
      * variable start and length, on plain and subscripted items, as a
      * sending item, a receiving item and in conditions.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 T                        PIC X(10) VALUE "ABCDEFGHIJ".
       01 P                        PIC 99 VALUE 3.
       01 L                        PIC 99 VALUE 2.
       01 B-T                      PIC X(5) OCCURS 3.
       01 I                        PIC 9 VALUE 2.
       01 X-TXT                    PIC X(8) VALUE "wordplay".
       01 X-LEN                    PIC 9 VALUE 4.
       01 N                        PIC 9(3) VALUE 7.
       PROCEDURE DIVISION.
           DISPLAY T(P:L)
           MOVE "xy" TO T(P:L)
           IF T(P:1) = "x"
               DISPLAY T
           END-IF
           DISPLAY T(8:)
           MOVE "hello" TO B-T(I)
           DISPLAY B-T(I)(P - 1:L + 1)
           MOVE X-TXT(1:X-LEN) TO B-T(I)(2:X-LEN)
           DISPLAY "[" B-T(I) "]"
           MOVE N TO T(1:3)
           MOVE ZEROS TO T(9:2)
           DISPLAY T
           MOVE SPACES TO T(4:)
           IF T(4:3) = SPACES
               DISPLAY "[" T "]"
           END-IF
           STOP RUN.
