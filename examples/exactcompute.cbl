       IDENTIFICATION DIVISION.
       PROGRAM-ID. F64C.
      * cobol2rust#7 (crustsmith seed 172): a COMPUTE whose exact result
      * has 17 or more digits must not lose its low digits.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 A PIC 9(6) VALUE 188369.
       01 B PIC 9(7)V999 VALUE 9382310.177.
       01 R PIC S9(17) VALUE 0.
       01 R2 PIC S9(15)V99 VALUE 0.
       01 R3 PIC S9(17) VALUE 0.
       PROCEDURE DIVISION.
           COMPUTE R = 9888 * A * B + 1577
           DISPLAY R
           COMPUTE R2 = A * B - 0.005
           DISPLAY R2
           COMPUTE R3 = 0 - 9888 * A * B
           DISPLAY R3
           STOP RUN.
