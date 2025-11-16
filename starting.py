'''# Variables 
# 1.1 String 
a= "Sukhdeep Singh "
print(f"Your name is {a}" ) # a new way to print
print("Your name is ",a ) # old way to print or use +  on the place of ,

# 1.2 Integer 
age = 18  # integer are always without " " or ' ' othervise it will be string
print(f"ypur age is {age}" )

#1.3 Float (It means the decimal number)
price = 10.99
print(f"the price of pizza is € {price}") # also you can add the currency 

#1.4 Boolean (True or False)
# mosttlay we use boolean in the if else statement but inside the code not in print 
# but in the print we can use it
student = True # 'T' and 'F' are  always capital in the boolean
print(f"you are a student {student}")

if student:   # eg of internal boolean (it automatically take the value of student)
    print("You are student ")   
else :
    print("you arre not student ")                                    

# 1.5 List (it is a collection of different data types)
A = [1,2,3,4,5]
B = [6,7,8,9,10]
print(len(A))
print(A+B) # it will add the two list
print(A*2) # it will multiply the list with 2
###print(A*B)# it will give an error because we can not multiply the two list
print(A[0]) # it will give the first element of the list
print(A[0:4]) # it will give the element from 0 to 4 (4 is not included)
A[0]=100 # it will change the first element of the list
print(A) # it will give the changed list

# 1.6 Tuple (it is a collection of different data types but it is immutable)
C=(1,2,6,5,2)
D=(7,8,9,10)
print(C)
print(C[0])
print(C+D)
#C[0]=50 # it will shoe error beacuse tuples  are immutable means that can not be changed 

#Typecasting just to show how to change the data type
print(type(C)) # it will show the type of the variable
G= 3.14
G= int(G) # it will change the float to int
print(G) # it will show the changed value of G

# Calculating the area of rectangle
length= int(input("Enter the length of rectangle: "))
Breath = int(input("Ente the breath of Rectangle :"))
Area = length*Breath
print(f"The area of Rectanlge is {Area}")

# Milbine game 
Adj1 = input("Adjective: ")
noun1 = input("Ente the name of animal : ")
noun2 = input("Enter the name of animal : ")
print(f"You go to a {Adj1} zoo ",f"You see a { noun1} and a {noun2} ")

# Now some ,athe,atical operator
# First way 
Friend = 5
Friend = Friend + 10 # it will add 1 to the friend
print(Friend)
# Second way
Friend2= 5
Friend2+=10
print(Friend2)
# Same with other operator *,/,-,

# Now some other maths operator 
ADC=10.5
ABC=20
AAA=56
print(round(ADC)) # it will round the number to the nearest integer
print(abs(ABC)) # it will give the absolute value of the number
print(max(ADC,ABC,AAA)) # it will give the maximum value of the number
print(min(ADC,ABC,AAA)) # it will give the minimum value of the number
print(pow(2,3)) # it will give the power of the number (2^3=8)
print(pow(2,3,4)) # it will give the power of the number and then mod with 4 (2^3%4=0)

# For more math function import math

import math 
print(math.pi)# it will print pie value of math 
print(math.e) # it will print e value of math more oner in physic 
print(math.ceil(ADC)) # it will give the ceil (means it alway go up)value of the number (10.5=11)
print(math.floor(ADC)) # it will give the floor (means it alway go down)value of the number (10.5=10)
print(round(math.sqrt(ADC))) # it will give the square root of the number (10.5=3.24)
# here i have also used the round function to round of the value 
'''
# Some exercises 
# 1.1 Write a program to calculate the area and circumtance of a circle 
import math 
Radius = float(input("Enter the radius of Circle :"))
Circumtance = 2*math.pi*Radius 
Area= math.pi*Radius**2
print(f"The Circumtance of Circle is {round(Circumtance,2)} \n The area of circle is {round(Area,2)}" )

# More detail 
Ques= input("What do you want to do : Circumtance or Area ? ")
Radius2=float(input("Enter the Radius : "))
if Ques=="Area":
    Area=math.pi*pow(Radius2,2) # Another way of powering 
    print(f"the arrea is {round(Area,2)}")
else :
    cir= math.pi*2*Radius2
    print(f"The circumtance is {round(cir,2)}") # Here the 2 will fix the number after decimal 


